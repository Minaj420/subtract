#!/usr/bin/env bash
# Yerel canlı UI önizlemesi (/vite, lead için). Argüman almaz. Fedora ve macOS.
#   bash scripts/vite-preview.sh
# Vite'ı (localhost:5173) ve izole test backend'ini (127.0.0.1:8000) hazırlar: çalışan
# izole önizlemeyi yeniden kullanır, yalnız eksik parçayı başlatır. Test verisi ignored
# tmp/vite-preview/ altındadır; data/, backend/data/ ve Plex kullanılmaz. Build almaz,
# süreç kapatmaz. Başarıda son satır "HAZIR: <adres>"; aksi halde "ENGEL: ..." ve exit != 0.
set -euo pipefail

[[ $# -eq 0 ]] || { echo "Kullanım: bash scripts/vite-preview.sh (argüman yok)" >&2; exit 2; }

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
py="$root/backend/.venv/bin/python"
[[ -x "$py" ]] || { echo "ENGEL: backend/.venv yok; docs/DEVELOPMENT.md kurulumunu yap."; exit 1; }
"$py" - "$root" <<'PY'
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

root = Path(sys.argv[1]).resolve()
preview = root / "tmp" / "vite-preview"
frontend = root / "frontend"
venv_bin = root / "backend" / ".venv" / "bin"
pid_file = preview / "backend.pid"
logs = [preview / "backend.log", preview / "vite.log"]
url = "http://localhost:5173"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def fail(message):
    print(f"ENGEL: {message}")
    sys.exit(1)


def output(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def busy(port):
    for host in ("127.0.0.1", "::1"):
        try:
            socket.create_connection((host, port), timeout=2).close()
            return True
        except OSError:
            pass
    return False


def listener(port, *extra):
    return output("lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", *extra)


def runs_in(pid, directory):
    # Birden çok veya hiç PID yoksa süreç bizim sayılmaz.
    if not pid.isdigit():
        return False
    return f"n{directory}" in output("lsof", "-a", "-p", pid, "-d", "cwd", "-Fn").splitlines()


def own_backend():
    # PID dosyasını yalnız bu betik, test dizinleriyle başlattığı backend için yazar.
    pid = listener(8000, "-t")
    recorded = pid_file.read_text().strip() if pid_file.is_file() else ""
    return pid == recorded and runs_in(pid, preview)


def own_vite():
    pid = listener(5173, "-t")
    return runs_in(pid, frontend) and "node_modules/.bin/vite" in output(
        "ps", "-ww", "-o", "args=", "-p", pid)


def get(address):
    try:
        with opener.open(address, timeout=5) as response:
            return response.status, response.read().decode()
    except (OSError, ValueError) as error:
        return getattr(error, "code", 0), ""


def plex_closed():
    # Etkin ayarı backend'den oku: iki Plex hedefi de açıkça kapalı olmalı.
    try:
        items = json.loads(get("http://127.0.0.1:8000/api/v1/settings")[1])["destinations"]
        found = {item["target"]: item["configured"] for item in items}
    except (ValueError, KeyError, TypeError):
        return False
    return all(found.get(name) is False for name in ("plex_music", "plex_video"))


def home_ok():
    status, body = get(f"{url}/")
    return status == 200 and '<div id="root">' in body


def start(cmd, cwd, env, log):
    with open(log, "wb") as sink:
        return subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=sink,
                                stderr=subprocess.STDOUT, start_new_session=True)


npm = shutil.which("npm")
if not shutil.which("lsof"):
    fail("lsof bulunamadı; portları kimin kullandığı doğrulanamıyor.")

# Herhangi bir şey başlatmadan önce iki portu da denetle.
backend_up, vite_up = busy(8000), busy(5173)
for port, up, own in ((8000, backend_up, own_backend), (5173, vite_up, own_vite)):
    if up and not own():
        print(listener(port) or "Süreç bilgisi okunamadı (başka kullanıcıya ait olabilir).")
        fail(f"{port} portunda başka süreç var; kapatılmadı.")
if backend_up and not plex_closed():
    fail("Çalışan backend'de Plex hedeflerinin kapalı olduğu doğrulanamadı; kullanılmadı.")
if not backend_up and os.path.lexists(preview / ".env"):
    # Backend çalışma dizinindeki .env'i okur; Plex yolu oradan gelebilir.
    fail(f"{preview / '.env'} var; backend başlatılmadı.")
if not vite_up and not (npm and (frontend / "node_modules/.bin/vite").exists()):
    fail("npm veya frontend/node_modules yok; docs/DEVELOPMENT.md kurulumunu yap.")

preview.mkdir(parents=True, exist_ok=True)
started = []
print("Backend:", "zaten çalışıyor" if backend_up else "başlatılıyor")
if not backend_up:
    # Kabuktaki DOWNLOADER_* ayarlarının hiçbiri (Plex dahil) devralınmaz. UVICORN_* da
    # silinir: UVICORN_ENV_FILE bu ayarları uygulama açılmadan geri yükleyebilir.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("DOWNLOADER_", "UVICORN_"))}
    env["PATH"] = f"{venv_bin}{os.pathsep}{env.get('PATH', os.defpath)}"
    for name in ("state", "staging", "library"):
        env[f"DOWNLOADER_{name.upper()}_DIR"] = str(preview / name)
    backend = start([str(venv_bin / "uvicorn"), "app.main:app", "--app-dir", str(root / "backend"),
                     "--host", "127.0.0.1", "--port", "8000"], preview, env, logs[0])
    pid_file.write_text(str(backend.pid))
    started.append(backend)
print("Vite:", "zaten çalışıyor" if vite_up else "başlatılıyor")
if not vite_up:
    started.append(start([npm, "run", "dev", "--", "--host", "localhost", "--strictPort"],
                         frontend, None, logs[1]))

status = 0
for _ in range(30):
    status = get(f"{url}/api/v1/settings")[0]
    if (status == 200 and home_ok()) or any(p.poll() is not None for p in started):
        break
    time.sleep(1)

if status != 200 or not own_backend() or not own_vite():
    for log in logs:
        if log.is_file():
            print(f"--- {log}", *log.read_text(errors="replace").splitlines()[-15:], sep="\n")
    fail(f"Önizleme doğrulanamadı (/api/v1/settings HTTP {status}).")
if not plex_closed():
    fail("Plex hedeflerinin kapalı olduğu doğrulanamadı.")
if not home_ok():
    fail("Ayar API'si yanıt veriyor ama ana sayfa açılmıyor.")
print(f"PID: backend {listener(8000, '-t')}, vite {listener(5173, '-t')}")
print(f"HAZIR: {url}/")
PY
