"""Container runtime: locked tool install, Deno/yt-dlp-ejs and the non-root start.

M6-Q6 runtime6: yt-dlp needs a JS runtime (Deno >= 2.3.0) and the
``yt-dlp-ejs`` companion for YouTube extraction. Those tests only read the
Dockerfile text; the metadata check snippet runs against a fake
``importlib.metadata.version``.

M7-S1 non-root: the ``downloader-start`` wrapper is extracted from the
Dockerfile heredoc and run with ``/bin/sh`` against ``tmp_path`` directories and
fake ``id``/``alembic``/``uvicorn`` binaries. No Docker, real database, network,
media or package is used.
"""

import importlib.metadata
import json
import os
import re
import shlex
import stat
import subprocess
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = REPO_ROOT / "Dockerfile"
PYPROJECT = REPO_ROOT / "backend" / "pyproject.toml"
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"
DENO_COPY = "COPY --from=denoland/deno:bin-2.9.8 /deno /usr/local/bin/deno"
UV_COPY = "COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv"
LOCK_COPY = "COPY backend/pyproject.toml backend/uv.lock backend/alembic.ini ./"
UV_SYNC = "RUN uv sync --locked --no-dev --extra container --no-editable"
YTDLP_REQUIREMENT = "yt-dlp[default]==2026.11.23"
START_COPY = 'COPY --chmod=0755 <<"EOF" /usr/local/bin/downloader-start'
START_END = "EOF"
ALEMBIC_LINE = "alembic upgrade head"
EXEC_LINE = (
    "exec uvicorn app.main:app --host 0.0.0.0 --port 8080 --timeout-graceful-shutdown 5"
)
UVICORN_ARGS = EXEC_LINE.split()[2:]
DB_FILES = ("downloader.db", "downloader.db-wal", "downloader.db-shm")


def _stages(text: str) -> dict[str, str]:
    """Split Dockerfile text into ``{stage name: body}`` at ``FROM ... AS``."""
    joined = text.replace("\\\n", " ")
    stages: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in joined.splitlines():
        match = re.match(r"FROM\s+\S+\s+AS\s+(\S+)", line, re.IGNORECASE)
        if match:
            current = stages.setdefault(match.group(1), [])
        elif current is not None:
            current.append(line)
    return {name: "\n".join(lines) for name, lines in stages.items()}


@pytest.fixture(scope="module")
def runtime_stage() -> str:
    stages = _stages(DOCKERFILE.read_text(encoding="utf-8"))
    assert "runtime" in stages
    return stages["runtime"]


def test_stage_split_separates_frontend_node_stage(runtime_stage: str) -> None:
    stages = _stages(DOCKERFILE.read_text(encoding="utf-8"))
    assert "npm ci" in stages["frontend-build"]
    assert "npm ci" not in runtime_stage
    assert "deno" not in stages["frontend-build"].lower()


def test_runtime_copies_pinned_official_deno_binary_onto_path(
    runtime_stage: str,
) -> None:
    assert DENO_COPY in runtime_stage.splitlines()
    # /usr/local/bin is on the python:3.12-slim PATH.
    assert "bin-2.9.8" in runtime_stage
    assert "curl" not in runtime_stage
    assert "remote-components" not in runtime_stage


def test_runtime_installs_from_pinned_uv_with_locked_sync(runtime_stage: str) -> None:
    lines = runtime_stage.splitlines()
    assert UV_COPY in lines
    assert LOCK_COPY in lines
    assert UV_SYNC in lines
    # uv and the lock inputs are present before the sync; app source too (non-editable build).
    sync_at = runtime_stage.index(UV_SYNC)
    assert runtime_stage.index(UV_COPY) < sync_at
    assert runtime_stage.index(LOCK_COPY) < sync_at
    assert runtime_stage.index("COPY backend/app ./app") < sync_at
    # No unlocked or dev installs.
    assert "pip install" not in runtime_stage
    assert "--extra dev" not in runtime_stage
    assert "--frozen" not in runtime_stage


def test_runtime_uses_project_venv_on_path(runtime_stage: str) -> None:
    assert 'ENV PATH="/app/.venv/bin:${PATH}"' in runtime_stage.splitlines()
    assert runtime_stage.index(UV_SYNC) < runtime_stage.index("ENV PATH=")
    # The wrapper resolves alembic/uvicorn through that PATH.
    assert runtime_stage.index("ENV PATH=") < runtime_stage.index(START_COPY)


def test_container_extra_pins_ytdlp_default_in_pyproject() -> None:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]
    assert extras["container"] == [YTDLP_REQUIREMENT]
    # The Docker-only pin must not leak into the shared runtime or dev sets.
    assert not any(d.lower().startswith("yt-dlp") for d in data["project"]["dependencies"])
    assert not any(d.lower().startswith("yt-dlp") for d in extras["dev"])


def test_ci_backend_uses_pinned_uv_and_locked_sync() -> None:
    ci = CI_WORKFLOW.read_text(encoding="utf-8")
    assert 'pip install "uv==0.13.13"' in ci
    assert "uv sync --locked --extra dev" in ci
    assert 'pip install ".[dev]"' not in ci


def test_runtime_keeps_existing_ffmpeg_and_cmd(runtime_stage: str) -> None:
    assert "apt-get install -y --no-install-recommends ffmpeg" in runtime_stage
    lines = start_script_lines()
    assert lines[-2:] == [ALEMBIC_LINE, EXEC_LINE]
    assert "HEALTHCHECK" in runtime_stage and "/api/v1/health" in runtime_stage


def _build_check_run(runtime_stage: str) -> str:
    runs = [
        line for line in runtime_stage.splitlines() if "deno --version" in line
    ]
    assert len(runs) == 1
    return runs[0]


def test_build_runs_version_checks_fail_fast(runtime_stage: str) -> None:
    run = _build_check_run(runtime_stage)
    assert run.lstrip().startswith("RUN deno --version")
    assert "&& yt-dlp --version" in run
    assert "&& python -c" in run
    # The checks run after the Deno copy, the locked sync and the venv PATH.
    assert runtime_stage.index(DENO_COPY) < runtime_stage.index(run)
    assert runtime_stage.index(UV_SYNC) < runtime_stage.index(run)
    assert runtime_stage.index("ENV PATH=") < runtime_stage.index(run)


def _metadata_snippet(runtime_stage: str) -> str:
    run = _build_check_run(runtime_stage)
    tokens = shlex.split(run.split("&& python -c", 1)[1])
    assert len(tokens) == 1
    return tokens[0]


def test_metadata_snippet_compiles_and_reads_ejs_version(
    runtime_stage: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    snippet = _metadata_snippet(runtime_stage)
    compile(snippet, "<dockerfile-snippet>", "exec")
    asked: list[str] = []

    def fake_version(name: str) -> str:
        asked.append(name)
        return "9.9.9"

    monkeypatch.setattr(importlib.metadata, "version", fake_version)
    exec(snippet, {})  # noqa: S102 - local snippet from the repo Dockerfile
    assert asked == ["yt-dlp-ejs"]
    assert "9.9.9" in capsys.readouterr().out


def test_metadata_snippet_fails_when_ejs_missing(
    runtime_stage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    snippet = _metadata_snippet(runtime_stage)

    def missing(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        exec(snippet, {})  # noqa: S102


# ---------------------------------------------------------------------------
# M7-S1 non-root start wrapper: static shape
# ---------------------------------------------------------------------------


def start_script_text() -> str:
    """Return the ``downloader-start`` heredoc body from the runtime stage."""
    lines = DOCKERFILE.read_text(encoding="utf-8").splitlines()
    runtime_from = max(
        i for i, line in enumerate(lines) if re.match(r"FROM\s+\S+\s+AS\s+runtime\b", line)
    )
    starts = [i for i, line in enumerate(lines) if line == START_COPY]
    assert len(starts) == 1, starts
    assert starts[0] > runtime_from
    body: list[str] = []
    for line in lines[starts[0] + 1:]:
        if line == START_END:
            return "\n".join(body) + "\n"
        body.append(line)
    raise AssertionError("downloader-start heredoc is not terminated")


def start_script_lines() -> list[str]:
    """Non-blank, stripped wrapper lines (shebang included)."""
    return [line.strip() for line in start_script_text().splitlines() if line.strip()]


def runtime_cmd() -> list[str]:
    stages = _stages(DOCKERFILE.read_text(encoding="utf-8"))
    cmds = [line for line in stages["runtime"].splitlines() if line.startswith("CMD ")]
    assert cmds, "runtime stage has no CMD"
    parsed = json.loads(cmds[-1][len("CMD "):])  # Exec (JSON) form only.
    assert isinstance(parsed, list) and all(isinstance(part, str) for part in parsed)
    return parsed


def test_runtime_cmd_is_the_start_wrapper_without_entrypoint_or_user() -> None:
    assert runtime_cmd() == ["downloader-start"]
    instructions = [
        line.split(None, 1)[0].upper()
        for line in DOCKERFILE.read_text(encoding="utf-8").splitlines()
        if line and not line[0].isspace()
    ]
    assert "ENTRYPOINT" not in instructions
    assert "USER" not in instructions


def test_runtime_sets_writable_home_and_cache(runtime_stage: str) -> None:
    joined = " ".join(runtime_stage.split())
    assert (
        "ENV HOME=/tmp/downloader-home XDG_CACHE_HOME=/tmp/downloader-home/.cache" in joined
    )


def test_start_wrapper_order_and_final_exec() -> None:
    lines = start_script_lines()
    assert lines[:2] == ["#!/bin/sh", "set -eu"]
    assert lines.count(ALEMBIC_LINE) == 1
    assert lines[-2:] == [ALEMBIC_LINE, EXEC_LINE]
    # State and DB checks come before Alembic.
    text = start_script_text()
    assert text.index("downloader.db-shm") < text.index(ALEMBIC_LINE)
    assert text.index("${DOWNLOADER_STATE_DIR:-/data/state}") < text.index(ALEMBIC_LINE)
    # No ownership/mode repair or fallback paths at startup.
    tokens = shlex.split(text, comments=True)
    for forbidden in ("chown", "chmod", "sudo", "su", "gosu", "setpriv"):
        assert forbidden not in tokens


def test_ci_docker_smoke_prepares_mounts_and_ids_before_compose() -> None:
    ci = CI_WORKFLOW.read_text(encoding="utf-8")
    job = ci[ci.index("  docker-smoke:"):]
    prepare = job.index("mkdir -p data/state data/staging data/library")
    assert prepare < job.index("docker compose")
    assert 'echo "DOWNLOADER_UID=$(id -u)" >> "$GITHUB_ENV"' in job
    assert 'echo "DOWNLOADER_GID=$(id -g)" >> "$GITHUB_ENV"' in job
    assert "stat -c '%u:%g' /proc/1" in job
    assert 'test "${status}" = "200"' in job
    assert "docker compose down" in job


# ---------------------------------------------------------------------------
# M7-S1 non-root start wrapper: behaviour under /bin/sh with fake tools
# ---------------------------------------------------------------------------

FAKE_ID = """#!/bin/sh
case "$1" in
    -u) echo "$FAKE_UID" ;;
    -g) echo "$FAKE_GID" ;;
    *) exit 2 ;;
esac
"""
FAKE_ALEMBIC = """#!/bin/sh
echo "alembic $* pid=$$" >> "$FAKE_LOG"
if [ -n "${FAKE_ALEMBIC_FAIL-}" ]; then exit 1; fi
"""
FAKE_UVICORN = """#!/bin/sh
echo "uvicorn $* pid=$$" >> "$FAKE_LOG"
"""

non_root_host = pytest.mark.skipif(
    os.name != "posix" or os.geteuid() == 0,
    reason="permission denial cannot be observed as root; verify on a non-root host",
)


@dataclass
class _Run:
    returncode: int
    stderr: str
    pid: int
    events: list[str]


class _Harness:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.script = tmp_path / "downloader-start"
        self.script.write_text(start_script_text(), encoding="utf-8")
        bindir = tmp_path / "bin"
        bindir.mkdir()
        for name, body in (("id", FAKE_ID), ("alembic", FAKE_ALEMBIC), ("uvicorn", FAKE_UVICORN)):
            path = bindir / name
            path.write_text(body, encoding="utf-8")
            path.chmod(0o755)
        self.state = tmp_path / "state"
        self.state.mkdir()
        self.home = tmp_path / "home"
        self.log = tmp_path / "events.log"
        self.env = {
            "PATH": f"{bindir}:/usr/bin:/bin",
            "HOME": str(self.home),
            "XDG_CACHE_HOME": str(self.home / ".cache"),
            "DOWNLOADER_STATE_DIR": str(self.state),
            "DOWNLOADER_UID": "1000",
            "DOWNLOADER_GID": "1000",
            "FAKE_UID": "1000",
            "FAKE_GID": "1000",
            "FAKE_LOG": str(self.log),
        }

    def run(self) -> _Run:
        process = subprocess.Popen(
            ["/bin/sh", str(self.script)], env=self.env, cwd=self.tmp,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        _, stderr = process.communicate(timeout=20)
        events = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
        return _Run(process.returncode, stderr.decode(), process.pid, events)


@pytest.fixture
def harness(tmp_path: Path) -> Iterator[_Harness]:
    h = _Harness(tmp_path)
    try:
        yield h
    finally:
        # Restore modes changed by permission tests so tmp_path can be cleaned.
        for path in (h.state, *(h.state / name for name in DB_FILES), tmp_path):
            if path.exists() and not path.is_symlink():
                path.chmod(0o700 if path.is_dir() else 0o600)


def _assert_refused(result: _Run, needle: str) -> None:
    assert result.returncode != 0, result
    # A failing tool (for example mkdir) may print its own line first.
    assert "downloader-start: " in result.stderr, result.stderr
    assert needle in result.stderr, result.stderr
    # Neither Alembic nor uvicorn started.
    assert result.events == [], result.events


def _assert_started(result: _Run) -> None:
    assert result.returncode == 0, result.stderr
    assert len(result.events) == 2, result.events
    alembic, uvicorn = result.events
    assert alembic.startswith(f"{ALEMBIC_LINE} pid=")
    assert alembic != f"{ALEMBIC_LINE} pid={result.pid}"
    # Same PID as the shell: uvicorn replaced it via exec (PID 1 in the image).
    assert uvicorn == f"uvicorn {' '.join(UVICORN_ARGS)} pid={result.pid}"


def test_start_runs_alembic_then_execs_uvicorn_as_matching_non_root(harness: _Harness) -> None:
    result = harness.run()
    _assert_started(result)
    assert result.stderr == ""
    cache = harness.home / ".cache"
    assert cache.is_dir()
    assert stat.S_IMODE(harness.home.stat().st_mode) == 0o700
    assert stat.S_IMODE(cache.stat().st_mode) == 0o700


def test_start_accepts_existing_regular_writable_db_files(harness: _Harness) -> None:
    for name in DB_FILES:
        (harness.state / name).write_bytes(b"existing")
    _assert_started(harness.run())
    for name in DB_FILES:
        assert (harness.state / name).read_bytes() == b"existing"


def test_state_dir_defaults_to_data_state(harness: _Harness) -> None:
    del harness.env["DOWNLOADER_STATE_DIR"]
    if Path("/data/state").exists():
        pytest.skip("/data/state exists on this host")
    _assert_refused(harness.run(), "state directory /data/state is missing")


@pytest.mark.parametrize(
    ("overrides", "needle"),
    [
        ({"FAKE_UID": "0", "DOWNLOADER_UID": "0"}, "refusing to run as root (UID 0)"),
        ({"FAKE_GID": "0", "DOWNLOADER_GID": "0"}, "refusing to run with root group (GID 0)"),
        ({"DOWNLOADER_UID": None}, "DOWNLOADER_UID must be a positive number"),
        ({"DOWNLOADER_GID": None}, "DOWNLOADER_GID must be a positive number"),
        ({"DOWNLOADER_UID": ""}, "DOWNLOADER_UID must be a positive number"),
        ({"DOWNLOADER_UID": "0"}, "DOWNLOADER_UID must be a positive number"),
        ({"DOWNLOADER_UID": "01000"}, "DOWNLOADER_UID must be a positive number"),
        ({"DOWNLOADER_UID": "10a0"}, "DOWNLOADER_UID must be a positive number"),
        ({"DOWNLOADER_UID": "-1000"}, "DOWNLOADER_UID must be a positive number"),
        ({"DOWNLOADER_UID": " 1000"}, "DOWNLOADER_UID must be a positive number"),
        ({"DOWNLOADER_GID": "00"}, "DOWNLOADER_GID must be a positive number"),
        ({"DOWNLOADER_GID": "1000 "}, "DOWNLOADER_GID must be a positive number"),
        ({"DOWNLOADER_UID": "1001"}, "DOWNLOADER_UID=1001 does not match"),
        ({"DOWNLOADER_GID": "1001"}, "DOWNLOADER_GID=1001 does not match"),
    ],
)
def test_start_refuses_root_missing_invalid_or_mismatched_ids(
    harness: _Harness, overrides: dict[str, str | None], needle: str
) -> None:
    for key, value in overrides.items():
        if value is None:
            harness.env.pop(key)
        else:
            harness.env[key] = value
    _assert_refused(harness.run(), needle)
    assert not harness.home.exists()


def test_start_refuses_missing_state_dir_without_creating_it(harness: _Harness) -> None:
    harness.state.rmdir()
    _assert_refused(harness.run(), "is missing or not a directory")
    assert not harness.state.exists()


def test_start_refuses_state_path_that_is_a_file(harness: _Harness) -> None:
    harness.state.rmdir()
    harness.state.write_bytes(b"")
    _assert_refused(harness.run(), "is missing or not a directory")


@pytest.mark.parametrize("name", DB_FILES)
@pytest.mark.parametrize("kind", ["directory", "dangling-symlink", "symlink-to-file"])
def test_start_refuses_non_regular_db_files(harness: _Harness, name: str, kind: str) -> None:
    path = harness.state / name
    if kind == "directory":
        path.mkdir()
    elif kind == "dangling-symlink":
        path.symlink_to(harness.tmp / "missing")
    else:
        target = harness.tmp / "elsewhere.db"
        target.write_bytes(b"x")
        path.symlink_to(target)
    _assert_refused(harness.run(), "is not a regular file")


@non_root_host
@pytest.mark.parametrize("mode", [0o300, 0o500, 0o600], ids=["no-read", "no-write", "no-exec"])
def test_start_refuses_inaccessible_state_dir(harness: _Harness, mode: int) -> None:
    harness.state.chmod(mode)
    _assert_refused(harness.run(), "is not readable, writable and searchable")


@non_root_host
@pytest.mark.parametrize("name", DB_FILES)
@pytest.mark.parametrize("mode", [0o400, 0o200], ids=["no-write", "no-read"])
def test_start_refuses_inaccessible_db_files_left_by_root(
    harness: _Harness, name: str, mode: int
) -> None:
    # Simulates a database/WAL/SHM file an earlier root container left behind.
    for other in DB_FILES:
        (harness.state / other).write_bytes(b"existing")
    (harness.state / name).chmod(mode)
    _assert_refused(harness.run(), "is not readable and writable")
    (harness.state / name).chmod(0o600)
    assert (harness.state / name).read_bytes() == b"existing"


@non_root_host
def test_start_refuses_when_home_cannot_be_created(harness: _Harness) -> None:
    locked = harness.tmp / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        harness.env["HOME"] = str(locked / "home")
        harness.env["XDG_CACHE_HOME"] = str(locked / "home" / ".cache")
        _assert_refused(harness.run(), "cannot create HOME")
    finally:
        locked.chmod(0o700)


def test_start_does_not_exec_uvicorn_when_alembic_fails(harness: _Harness) -> None:
    harness.env["FAKE_ALEMBIC_FAIL"] = "1"
    result = harness.run()
    assert result.returncode != 0
    assert len(result.events) == 1 and result.events[0].startswith(ALEMBIC_LINE)
