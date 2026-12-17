"""scripts/vite-preview.sh must never hand a Plex folder to the preview backend.

Runs the real script and the real backend in a throwaway repo layout on free ports;
"Plex" is an empty temporary folder. npm and lsof are stubs.
"""

import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Stands in for Vite: exits once the backend answers, which ends the script's wait loop.
VITE_STUB = """\
import socket, sys, time
for _ in range(200):
    try:
        socket.create_connection(("127.0.0.1", {port}), timeout=1).close()
        break
    except OSError:
        time.sleep(0.1)
sys.exit(1)
"""


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def executable(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def test_inherited_settings_never_reach_plex(tmp_path: Path) -> None:
    repo, stubs, plex = tmp_path / "repo", tmp_path / "stubs", tmp_path / "plex"
    plex.mkdir()
    backend_port, vite_port = free_port(), free_port()
    python = shlex.quote(sys.executable)

    script = repo / "scripts" / "vite-preview.sh"
    script.parent.mkdir(parents=True)
    text = (ROOT / "scripts" / "vite-preview.sh").read_text(encoding="utf-8")
    script.write_text(
        text.replace("8000", str(backend_port)).replace("5173", str(vite_port)),
        encoding="utf-8",
    )
    executable(repo / "backend/.venv/bin/python", f'exec {python} "$@"')
    executable(repo / "backend/.venv/bin/uvicorn", f'exec {python} -m uvicorn "$@"')
    (repo / "backend/app").symlink_to(ROOT / "backend" / "app")
    vite = repo / "frontend/node_modules/.bin/vite"
    vite.parent.mkdir(parents=True)
    vite.write_text(VITE_STUB.format(port=backend_port))
    executable(stubs / "npm", f"exec {python} {shlex.quote(str(vite))}")
    executable(stubs / "lsof", "exit 1")

    dev_env = tmp_path / "dev.env"
    dev_env.write_text(f"DOWNLOADER_PLEX_MUSIC_DIR={plex}\nDOWNLOADER_PLEX_VIDEO_DIR={plex}\n")
    before = plex.stat().st_mtime_ns
    pid_file = repo / "tmp/vite-preview/backend.pid"
    try:
        result = subprocess.run(
            ["bash", str(script)], capture_output=True, text=True, timeout=90,
            env={
                **os.environ,
                "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
                "UVICORN_ENV_FILE": str(dev_env),
                "DOWNLOADER_PLEX_MUSIC_DIR": str(plex),
                "downloader_plex_video_dir": str(plex),
            },
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        address = f"http://127.0.0.1:{backend_port}/api/v1/settings"
        with opener.open(address, timeout=5) as response:
            settings = json.load(response)
    finally:
        if pid_file.is_file():
            os.kill(int(pid_file.read_text()), signal.SIGTERM)

    configured = {d["target"]: d["configured"] for d in settings["destinations"]}
    assert configured == {"app_library": True, "plex_music": False, "plex_video": False}
    # The startup write check touches every configured root, so an unchanged mtime
    # proves that nothing was written, not even temporarily.
    assert plex.stat().st_mtime_ns == before and list(plex.iterdir()) == []
    # Without a real Vite the script must not announce a link.
    assert result.returncode == 1 and "HAZIR" not in result.stdout
