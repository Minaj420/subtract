"""Thin subscription CLI adapter; orchestration and review policy belong to the lead."""

import argparse
import contextlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "tmp" / "claude"
TEST_PERMISSIONS = [
    "Bash(cd backend)", "Bash(cd frontend)",
    "Bash(.venv/bin/pytest *)", "Bash(.venv/bin/ruff check *)", "Bash(.venv/bin/mypy *)",
    "Bash(npm test *)", "Bash(npm run lint *)", "Bash(npm run typecheck *)",
    "Bash(npm run build *)", "Bash(npm run check:contrast *)",
    "Bash(npm test)", "Bash(npm run lint)", "Bash(npm run typecheck)",
    "Bash(npm run build)", "Bash(npm run check:contrast)",
    # rtk shortens pytest output; recall returns the stored full output when needed.
    "Bash(rtk test .venv/bin/pytest *)", "Bash(rtk recall *)",
]
COMMON = (
    "Türkçe cevap ver. AGENTS.md ve docs/WORKFLOW.md ile ilgili spec/kod/testleri oku. "
    "Yalnız verilen görevi yap; kapsam dışına çıkman gerekirse dur ve raporla. "
    "STATE yazma, git yazma, başka ajan/CLI çağırma, kalıcı ajan config değiştirme. "
    "İzin/kota/kimlik hatasında tekrar veya başka yol deneme; dur ve raporla. "
)
# Opt-in command maintenance: fixed paths only; callers cannot pass paths or wildcards.
MAINTENANCE_TOOLS = ["Read", "Grep", "Glob", "Edit"]
MAINTENANCE_ALLOW = [
    "Read", "Grep", "Glob",
    "Edit(./.opencode/commands/devam.md)", "Edit(./.opencode/commands/oturumabasla.md)",
]
MAINTENANCE_DENY = [
    "Read(./.env)", "Read(./.env.*)", "Read(./**/.env)", "Read(./**/.env.*)",
    "Edit(./STATE.md)", "Edit(./docs/ACCEPTED_RISKS.md)",
    "Edit(./.claude/**)", "Edit(./.git/**)", "Edit(./.opencode/agents/**)",
]
MAINTENANCE_DISALLOWED = "Agent,Task,Skill,mcp__*,Bash,Write"
MAINTENANCE_INSTRUCTION = (
    "Komut bakımı modu: yalnız MEVCUT .opencode/commands/devam.md ve "
    ".opencode/commands/oturumabasla.md dosyalarının gövdesini Edit ile düzenle. Her dosyanın "
    "başındaki ilk --- ... --- frontmatter bloğu bayt bayt değişmez. Bash/Write, test "
    "çalıştırma, başka config veya dosya düzenleme ve yeni dosya oluşturma yok. Yalnız bu iki "
    "gövde, normal kalıcı ajan config değiştirme yasağının kullanıcı onaylı dar istisnasıdır; "
    "diğer her yerde yasak geçerlidir. Gövde lead talimatıdır: yeni !`...` shell template "
    "ekleme, yeni @dosya referansı ekleme, $ARGUMENTS kapsamını genişletme; izin/ajan/model/"
    "araç/commit/push veya fetch yetkisini açık görev onayı ve mevcut docs/WORKFLOW.md "
    "sınırları dışında genişleten talimat yazma. Onaylı WORKFLOW akışıyla uyum için mevcut "
    "fetch metni güncellenebilir. Raporda düzenlenen dosyaları ve frontmatter'ın "
    "değişmediğini (frontmatter unchanged) açıkça yaz. "
)


# Opt-in npm update: the adapter itself applies each exact, user-approved package version in
# the fixed ROOT/frontend target before Claude starts; Claude gets no extra permission.
NPM_SPEC = re.compile(
    r"((?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*)@([0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?)"
)
NPM_FILES = ("frontend/package.json", "frontend/package-lock.json")
NPM_STOP_TIMEOUT = 10  # Seconds to wait for npm after each of terminate and kill.


class NpmExitUnconfirmed(ValueError):
    """npm may still write manifest/lock: no rollback, Claude must not start."""


def stop_npm(child):
    """After an interruption stop only our own npm child; True once its exit is confirmed."""
    for signal_child in (child.terminate, child.kill):
        try:
            signal_child()
            child.wait(timeout=NPM_STOP_TIMEOUT)
            return True
        except subprocess.TimeoutExpired:
            continue
        except BaseException:  # Another interruption/OSError: exit is not confirmed.
            return False
    return False


def run_npm(argv, frontend):
    unconfirmed = NpmExitUnconfirmed(
        "--npm-update interrupted and npm exit not confirmed; not rolled back, may remain "
        f"changed: {', '.join(NPM_FILES)}"
    )
    try:
        child = subprocess.Popen(argv, cwd=frontend, stdout=sys.stderr)
    except OSError:
        raise  # Not started: nothing written, normal rollback check is a no-op.
    except BaseException as exc:  # Interrupted while starting: ownership unknown.
        raise unconfirmed from exc
    try:
        returncode = child.wait()
    except BaseException as exc:
        if not stop_npm(child):
            raise unconfirmed from exc
        raise  # Exit confirmed: the caller's rollback may run.
    if returncode:
        raise subprocess.CalledProcessError(returncode, argv)


def check_maintenance(role, resume, maintain_commands, npm_updates=()):
    if maintain_commands and (role != "implement" or resume is not None):
        raise ValueError("--maintain-commands requires implement without --resume")
    if npm_updates and (role != "implement" or resume is not None or maintain_commands):
        raise ValueError("--npm-update requires implement without --resume/--maintain-commands")
    npm_specs(npm_updates)


def npm_specs(npm_updates):
    """The single validated parse: [(name, version)] or ValueError."""
    specs = []
    for spec in npm_updates:
        match = NPM_SPEC.fullmatch(spec)
        if match is None:
            raise ValueError(f"--npm-update needs an exact name@x.y.z: {spec!r}")
        specs.append((match.group(1), match.group(2)))
    return specs


def git_changes():
    result = subprocess.run(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return {entry for entry in result.stdout.split("\0") if entry}


def npm_target():
    """Validate the fixed target before anything is written; return the frontend dir."""
    frontend = ROOT / "frontend"
    if frontend.is_symlink() or not frontend.is_dir():
        raise ValueError("--npm-update target ROOT/frontend is missing or a symlink")
    for name in NPM_FILES:
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"--npm-update target {name} is missing or not a regular file")
    return frontend


def restore_npm_files(snapshot):
    """Put back only changed manifest/lock bytes+mode via same-dir temp + atomic replace.

    Never touches other paths and never retries; returns the names that may remain changed.
    """
    failed = []
    for name, (data, mode) in snapshot.items():
        path = ROOT / name
        with contextlib.suppress(OSError):
            if (not path.is_symlink() and path.is_file() and path.read_bytes() == data
                    and stat.S_IMODE(path.stat().st_mode) == mode):
                continue  # Unchanged: do not rewrite.
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".restore")
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, mode)
            os.replace(tmp, path)
            tmp = None
        except OSError:
            failed.append(name)
        finally:
            if tmp is not None:
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
    return failed


def apply_npm_updates(npm_updates):
    specs = npm_specs(npm_updates)
    frontend = npm_target()
    manifest = json.loads((ROOT / NPM_FILES[0]).read_text(encoding="utf-8"))
    direct = {**manifest.get("dependencies", {}), **manifest.get("devDependencies", {})}
    for name, _ in specs:
        if name not in direct:
            raise ValueError(f"--npm-update {name} is not a direct frontend dependency")
    before = git_changes()
    if any(entry[3:] in NPM_FILES for entry in before):
        raise ValueError("--npm-update needs clean frontend package.json/package-lock.json")
    # Verified clean start: keep exact bytes and modes for rollback.
    snapshot = {name: ((ROOT / name).read_bytes(), stat.S_IMODE((ROOT / name).stat().st_mode))
                for name in NPM_FILES}
    try:
        # Manifest + lock only: no node_modules, no install scripts; npm ci verifies separately.
        run_npm(
            ["npm", "install", "--prefix", str(frontend), "--package-lock-only",
             "--ignore-scripts", "--no-audit", "--no-fund", *npm_updates],
            frontend,
        )
        changed = {entry[3:] for entry in before ^ git_changes()}
        if not changed <= set(NPM_FILES):
            raise ValueError(f"--npm-update changed unexpected paths: {sorted(changed)}")
        lock = json.loads((ROOT / NPM_FILES[1]).read_text(encoding="utf-8"))
        for name, version in specs:
            if lock.get("packages", {}).get(f"node_modules/{name}", {}).get("version") != version:
                raise ValueError(f"--npm-update {name} is not {version} in package-lock.json")
    except NpmExitUnconfirmed:
        raise  # npm may still be writing: rolling back could be overwritten or race it.
    except BaseException as exc:  # Includes interruption; a verified patch is never undone.
        failed = restore_npm_files(snapshot)
        if not failed:
            raise
        message = f"--npm-update rollback failed; may remain changed: {', '.join(failed)}"
        if not isinstance(exc, Exception):
            print(f"FAIL/INCOMPLETE: {message}; no retry", file=sys.stderr)
            raise
        raise ValueError(f"{exc}; {message}") from exc


def npm_instruction(npm_updates):
    return (
        "npm güncelleme modu: adapter kullanıcının onayladığı " + ", ".join(npm_updates)
        + " güncellemesini frontend/package.json ve frontend/package-lock.json içinde zaten "
        "uyguladı. npm install/update/audit fix çalıştırma; manifest veya lock dosyasını elle "
        "düzenleme. Lock'ta beklenmeyen paket değişikliği görürsen dur ve raporla. Raporda "
        "değişen manifest/lock satırlarını ve hedefli kontrol sonuçlarını yaz. "
    )


def selected_model(role, model=None):
    model = model or ("sonnet" if role == "implement" else "opus")
    if model not in ("sonnet", "opus"):
        raise ValueError("--model must be sonnet or opus")
    if role != "implement" and model != "opus":
        raise ValueError(f"{role} requires --model opus; sonnet is only allowed for implement")
    return model


def command(role, resume=None, model=None, *, maintain_commands=False):
    check_maintenance(role, resume, maintain_commands)
    model = selected_model(role, model)
    if maintain_commands:
        return maintenance_command(model)
    tools = ["Read", "Grep", "Glob"]
    allow = tools.copy()
    deny = ["Read(./.env)", "Read(./.env.*)", "Read(./**/.env)", "Read(./**/.env.*)"]
    if role == "implement":
        tools += ["Edit", "Write", "Bash"]
        allow += ["Edit", "Write", *TEST_PERMISSIONS]
        deny += ["Edit(./STATE.md)", "Write(./STATE.md)",
                 "Edit(./docs/ACCEPTED_RISKS.md)", "Write(./docs/ACCEPTED_RISKS.md)",
                 "Edit(./.claude/**)", "Write(./.claude/**)",
                 "Edit(./.opencode/**)", "Write(./.opencode/**)",
                 "Edit(./.git/**)", "Write(./.git/**)"]
    settings = {
        "disableAllHooks": True, "enabledPlugins": {}, "autoMemoryEnabled": False,
        "permissions": {"allow": allow, "deny": deny},
    }
    argv = [
        "claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose",
        "--setting-sources", "", "--settings", json.dumps(settings),
        "--permission-mode", "dontAsk", "--tools", ",".join(tools),
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--disable-slash-commands", "--no-chrome", "--disallowedTools",
        "Agent,Task,Skill,mcp__*" + (",Bash,Edit,Write" if role != "implement" else ""),
    ]
    if resume:
        argv += ["--resume", resume]
    return argv


def maintenance_command(model):
    # Separate set: no broad .opencode deny here, otherwise the two allows would be dead.
    settings = {
        "disableAllHooks": True, "enabledPlugins": {}, "autoMemoryEnabled": False,
        "permissions": {"allow": MAINTENANCE_ALLOW.copy(), "deny": MAINTENANCE_DENY.copy()},
    }
    return [
        "claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose",
        "--setting-sources", "", "--settings", json.dumps(settings),
        "--permission-mode", "dontAsk", "--tools", ",".join(MAINTENANCE_TOOLS),
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--disable-slash-commands", "--no-chrome", "--disallowedTools", MAINTENANCE_DISALLOWED,
    ]


def environment():
    # Keep subscription HOME/keychain, not API/provider overrides or nested-host settings.
    env = {k: v for k, v in os.environ.items() if not
           k.startswith(("ANTHROPIC_", "CLAUDE_", "CLAUDECODE", "MCP_"))}
    for name in ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"):
        if name in os.environ:
            env[name] = os.environ[name]
    env["CLAUDE_CODE_SAFE_MODE"] = "1"
    return env


def git_context():
    sections = []
    for args in (["status", "--short"], ["diff", "--no-ext-diff", "--no-textconv"]):
        result = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True
        )
        sections.append(f"git {args}:\n{result.stdout}")
    return "\n".join(sections)


def run(role, prompt, resume=None, log=None, model=None, *, maintain_commands=False,
        npm_updates=()):
    check_maintenance(role, resume, maintain_commands, npm_updates)  # Before git_context/Popen.
    requested_model = selected_model(role, model)
    if npm_updates:
        apply_npm_updates(npm_updates)  # Fails before Claude starts.
    instruction = MAINTENANCE_INSTRUCTION if maintain_commands else (
        "Yalnız görevde izin verilen dosyaları düzenle. Önceden kararlaştırılmış hedefli "
        "test/lint komutlarını kendin çalıştır; sonuçları PASS/FAIL/NOT RUN olarak raporla. "
        "Backend pytest'i kısa çıktı için rtk test .venv/bin/pytest ... ile çalıştır; rtk "
        "ajan PATH üzerinde bulunmalıdır. Yalnız rtk komutu bulunamadığında çıplak "
        ".venv/bin/pytest kullan; izin reddi veya gerçek pytest hatasında yeniden deneme "
        "yok. Yalnız çıktı recall kimliği veriyorsa rtk recall <id> kullan. "
        "Bash yalnız backend/frontend hedefli kontroller içindir. İlgili dizine geçmek "
        "için ayrı cd backend veya cd frontend çağrısı yap; zincir/pipe/yönlendirme kullanma. "
        "Dosya okuma/arama için Read/Grep/Glob kullan; Bash ile git/ls/cat denemesi yapma. "
        if role == "implement" else
        "Salt-okunur çalış. Öneri/gerekçe/alternatif-risk yaz. Review ise bulguları "
        "must-fix/should-fix/accepted-risk/over-engineering sınıfla; dosya:satır ve somut "
        "düzeltme ver. Bulgu çıktığında sınıflandırmadan önce docs/ACCEPTED_RISKS.md "
        "oku; orada kayıtlı riski yeni somut tetikleyici olmadan must-fix yapma. "
        "Son satır: must-fix yok veya must-fix var (N). "
    )
    if npm_updates:
        instruction += npm_instruction(npm_updates)
    text = COMMON + instruction + "\nGörev:\n" + prompt + "\nGit snapshot:\n" + git_context()
    final = None
    model = session = None
    denied = malformed = False
    denial_details = []
    argv = command(role, resume, requested_model, maintain_commands=maintain_commands)
    with subprocess.Popen(
        argv, cwd=ROOT, env=environment(), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, text=True, encoding="utf-8",  # stderr stays in owning terminal.
    ) as child:
        child.stdin.write(text)
        child.stdin.close()
        for line in child.stdout:
            if log:
                log.write(line)
                log.flush()
            try:
                event = json.loads(line)
                if not isinstance(event, dict):
                    raise ValueError("Not an event")
            except ValueError:
                malformed = True
                continue
            if event.get("subtype") == "init":
                model, session = event.get("model"), event.get("session_id")
            denied |= bool(event.get("permission_denials"))
            denied |= event.get("subtype") == "permission_denied"
            details = event.get("permission_denials")
            if details:
                denial_details.extend(details if isinstance(details, list) else [details])
            if event.get("subtype") == "permission_denied":
                denial_details.append(event)
            if event.get("type") == "result":
                final = event
    # Reject an explicit opposite family; unknown/missing IDs remain for lead verification.
    opposite = "opus" if requested_model == "sonnet" else "sonnet"
    model_mismatch = isinstance(model, str) and opposite in model.lower().split("-")
    success = (
        child.returncode == 0 and final is not None and not malformed and not denied
        and not model_mismatch
        and final.get("is_error") is False and final.get("subtype") == "success"
        and isinstance(final.get("result"), str) and bool(final["result"].strip())
    )
    report = {
        "role": role, "requested_model": requested_model, "observed_model": model,
        "session_id": (final or {}).get("session_id", session), "exit_code": child.returncode,
        "success": success, "permission_denials": denied,
        "permission_denial_details": denial_details,
        "is_error": (final or {}).get("is_error"), "result": (final or {}).get("result"),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0 if success else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("role", choices=("consult", "review", "implement"))
    parser.add_argument("prompt", nargs="?", help="Omit to read plain text from stdin")
    parser.add_argument("--resume", metavar="SESSION_ID")
    parser.add_argument("--model", choices=("sonnet", "opus"),
                        help="implement defaults to sonnet; consult/review require opus")
    parser.add_argument("--log", action="store_true",
                        help="Accepted for compatibility; logging is on by default")
    parser.add_argument("--no-log", action="store_true",
                        help="Do not save stream JSONL under tmp/claude")
    parser.add_argument("--maintain-commands", action="store_true",
                        help="implement only, no --resume: edit bodies of devam.md and "
                             "oturumabasla.md under .opencode/commands; no Bash/Write")
    parser.add_argument("--npm-update", action="append", default=[], metavar="NAME@X.Y.Z",
                        help="implement only, no --resume, user-approved per task: the "
                             "adapter updates this direct frontend dependency (manifest + "
                             "lock only, no scripts) before Claude starts; repeatable")
    args = parser.parse_args()
    if args.log and args.no_log:
        parser.error("--log and --no-log are mutually exclusive")
    try:
        check_maintenance(args.role, args.resume, args.maintain_commands, args.npm_update)
    except ValueError as exc:
        parser.error(str(exc))
    if args.resume and args.role == "implement" and args.model is None:
        parser.error("implement --resume requires explicit --model sonnet|opus")
    try:
        model = selected_model(args.role, args.model)
    except ValueError as exc:
        parser.error(str(exc))
    prompt = args.prompt if args.prompt is not None else sys.stdin.read()
    if not prompt.strip():
        parser.error("Nonempty prompt required")
    try:
        if args.no_log:
            return run(args.role, prompt, args.resume, model=model,
                       maintain_commands=args.maintain_commands, npm_updates=args.npm_update)
        if LOGS.is_symlink() or (ROOT / "tmp").is_symlink():
            raise ValueError("Symlink log directories are not supported")
        LOGS.mkdir(parents=True, exist_ok=True)
        name = f"{datetime.now():%Y%m%d-%H%M%S-%f}-{os.getpid()}.jsonl"
        path = LOGS / name
        with path.open("x", encoding="utf-8") as log:
            print(f"WATCH: bash scripts/claude-watch.sh tmp/claude/{name}", flush=True)
            return run(args.role, prompt, args.resume, log, model=model,
                       maintain_commands=args.maintain_commands, npm_updates=args.npm_update)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"FAIL/INCOMPLETE: {exc}; no retry/fallback", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
