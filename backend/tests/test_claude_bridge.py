"""Adapter protocol tests using a fake subprocess; never invoke Claude or change modes."""

import importlib.util
import io
import json
import os
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def events():
    return [
        {"type": "system", "subtype": "init", "model": "claude-opus-fake", "session_id": "s1"},
        {"type": "assistant", "message": {"content": [
            {"type": "text", "text": "Öneri ve gerekçe"},
            {"type": "tool_use", "name": "Bash", "input": {"command": "npm test"}},
        ]}},
        {"type": "result", "subtype": "success", "is_error": False,
         "permission_denials": [], "result": "must-fix yok", "session_id": "s1"},
    ]


@pytest.fixture
def bridge(monkeypatch, tmp_path):
    module = load("claude-agent")
    monkeypatch.setattr(module, "git_context", lambda: "fixed read-only snapshot")
    # Logging is on by default; never write into the real repo tmp/claude.
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "LOGS", tmp_path / "tmp" / "claude")
    calls = []

    class Input(io.StringIO):
        def close(self):
            self.saved = self.getvalue()
            super().close()

    class Child:
        def __init__(self, argv, **kwargs):
            self.argv, self.kwargs = argv, kwargs
            self.stdin = Input()
            self.stdout = io.StringIO("".join(json.dumps(e) + "\n" for e in module.events))
            self.returncode = module.exit_code
            calls.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    module.events, module.exit_code, module.calls = events(), 0, calls
    monkeypatch.setattr(module.subprocess, "Popen", Child)
    return module


def test_argv_stdin_and_inherited_settings_isolation(bridge, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-inherited")
    monkeypatch.setenv("ANTHROPIC_MODEL", "sonnet")
    monkeypatch.setenv("CLAUDECODE", "parent")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "subscription")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/custom/abonelik-ayarları")
    prompt = 'literal $(touch /nope); " --tools Bash'
    assert bridge.run("review", prompt) == 0
    child = bridge.calls[0]
    argv, env = child.argv, child.kwargs["env"]
    assert argv[:4] == ["claude", "-p", "--model", "opus"]
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob"
    assert argv[argv.index("--mcp-config") + 1] == '{"mcpServers":{}}'
    assert {"--strict-mcp-config", "--disable-slash-commands", "--no-chrome"} <= set(argv)
    assert "--bare" not in argv and "--dangerously-skip-permissions" not in argv
    assert prompt not in argv and prompt in child.stdin.saved
    assert "fixed read-only snapshot" in child.stdin.saved
    assert not child.kwargs.get("shell") and child.kwargs["cwd"] == bridge.ROOT
    assert child.kwargs["encoding"] == "utf-8"
    settings = json.loads(argv[argv.index("--settings") + 1])
    assert settings["disableAllHooks"] and not settings["enabledPlugins"]
    assert settings["permissions"]["allow"] == ["Read", "Grep", "Glob"]
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_MODEL" not in env
    assert "CLAUDECODE" not in env and env["CLAUDE_CODE_OAUTH_TOKEN"] == "subscription"
    assert env["CLAUDE_CODE_SAFE_MODE"] == "1"
    assert env["CLAUDE_CONFIG_DIR"] == "/custom/abonelik-ayarları"
    report = json.loads(capsys.readouterr().out)
    assert report["observed_model"] == "claude-opus-fake" and report["session_id"] == "s1"
    assert report["result"] == "must-fix yok" and report["exit_code"] == 0


@pytest.mark.parametrize("role,model", [
    ("consult", "opus"), ("review", "opus"), ("implement", "sonnet"), ("implement", "opus"),
])
def test_resume_sends_current_role_settings_to_cli(bridge, role, model):
    # Fake argv coverage only; this does not prove live cross-role resume isolation.
    bridge.events[0]["model"] = f"claude-{model}-fake"
    assert bridge.run(role, "Scope and targeted commands decided by lead",
                      resume="session-id", model=model) == 0
    argv = bridge.calls[0].argv
    assert argv[argv.index("--model") + 1] == model
    assert argv[-2:] == ["--resume", "session-id"]
    settings = json.loads(argv[argv.index("--settings") + 1])
    allow = settings["permissions"]["allow"]
    tools = argv[argv.index("--tools") + 1].split(",")
    if role == "implement":
        assert {"Edit", "Write", "Bash"} <= set(tools)
        assert "Edit" in allow and "Write" in allow and "Bash" not in allow
        assert "Bash(.venv/bin/pytest *)" in allow
        assert "Bash(.venv/bin/ruff check *)" in allow
        assert "Bash(.venv/bin/mypy *)" in allow and "Bash(npm test)" in allow
        assert "Edit(./STATE.md)" in settings["permissions"]["deny"]
        assert "Write(./docs/ACCEPTED_RISKS.md)" in settings["permissions"]["deny"]
    else:
        assert tools == ["Read", "Grep", "Glob"]
        assert not any(x.startswith("Bash") or x in {"Edit", "Write"} for x in allow)
        assert "Bash,Edit,Write" in argv[argv.index("--disallowedTools") + 1]
    assert not any("git " in x or "opencode" in x or "claude " in x for x in allow)


@pytest.mark.parametrize("failure", ["exit", "missing", "is_error", "denial", "deny-event",
                                     "malformed", "empty"])
def test_failed_or_incomplete_call_is_not_success(bridge, capsys, failure):
    if failure == "exit":
        bridge.exit_code = 7
    elif failure == "missing":
        bridge.events.pop()
    elif failure == "is_error":
        bridge.events[-1]["is_error"] = True
    elif failure == "denial":
        bridge.events[-1]["permission_denials"] = [{"tool_name": "Write"}]
    elif failure == "deny-event":
        bridge.events.insert(1, {"type": "system", "subtype": "permission_denied"})
    elif failure == "malformed":
        bridge.events.insert(1, ["not an event"])
    elif failure == "empty":
        bridge.events[-1]["result"] = ""
    assert bridge.run("consult", "advice") == 1
    report = json.loads(capsys.readouterr().out)
    assert report["success"] is False
    if failure == "denial":
        assert report["permission_denials"] is True
        assert report["permission_denial_details"] == [{"tool_name": "Write"}]
    elif failure == "deny-event":
        assert report["permission_denials"] is True
        assert report["permission_denial_details"] == [
            {"type": "system", "subtype": "permission_denied"}
        ]
    assert len(bridge.calls) == 1  # No adapter retry or fallback.


def test_plain_stdin_and_optional_log(bridge, monkeypatch, tmp_path, capsys):
    bridge.events[0]["model"] = "claude-sonnet-fake"
    monkeypatch.setattr(bridge, "ROOT", tmp_path)
    monkeypatch.setattr(bridge, "LOGS", tmp_path / "tmp" / "claude")
    monkeypatch.setattr(sys, "argv", [
        "bridge", "implement", "--log", "--resume", "s1", "--model", "sonnet",
    ])
    monkeypatch.setattr(sys, "stdin", io.StringIO("Allowed files: example.py; targeted tests ..."))
    assert bridge.main() == 0
    logs = list(bridge.LOGS.glob("*.jsonl"))
    assert len(logs) == 1 and json.loads(logs[0].read_text().splitlines()[-1]) == events()[-1]
    assert [p.name for p in bridge.LOGS.iterdir()] == [logs[0].name]
    assert "Allowed files: example.py" in bridge.calls[0].stdin.saved
    output = capsys.readouterr().out
    assert f"WATCH: bash scripts/claude-watch.sh tmp/claude/{logs[0].name}" in output


@pytest.mark.parametrize("argv", [["unknown", "prompt"],
                                 ["implement", "a", "extra"]])
def test_unknown_role_or_arg_does_not_invoke_claude(bridge, monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["bridge", *argv])
    with pytest.raises(SystemExit):
        bridge.main()
    assert not bridge.calls


@pytest.mark.parametrize("role,model,expected", [
    ("implement", None, "sonnet"), ("implement", "opus", "opus"),
    ("consult", None, "opus"), ("review", None, "opus"),
    ("consult", "opus", "opus"), ("review", "opus", "opus"),
])
def test_cli_model_selection_and_report(bridge, monkeypatch, capsys, role, model, expected):
    argv = ["bridge", role, "Scoped task"]
    if model:
        argv += ["--model", model]
    monkeypatch.setattr(sys, "argv", argv)
    bridge.events[0]["model"] = f"claude-{expected}-fake"
    assert bridge.main() == 0
    assert bridge.calls[0].argv[:4] == ["claude", "-p", "--model", expected]
    output = capsys.readouterr().out
    assert output.startswith("WATCH: bash scripts/claude-watch.sh tmp/claude/")
    report = json.loads(output[output.index("{"):])
    assert report["requested_model"] == expected
    assert report["observed_model"] == f"claude-{expected}-fake"
    assert report["success"] is True


@pytest.mark.parametrize("argv,error", [
    (["consult", "task", "--model", "sonnet"], "consult requires --model opus"),
    (["review", "task", "--model", "sonnet"], "review requires --model opus"),
    (["implement", "task", "--model", "haiku"], "invalid choice"),
    (["implement", "--resume", "s1"],
     "implement --resume requires explicit --model sonnet|opus"),
])
def test_invalid_model_rejected_before_provider(bridge, monkeypatch, capsys, argv, error):
    monkeypatch.setattr(sys, "argv", ["bridge", *argv])
    with pytest.raises(SystemExit) as exc:
        bridge.main()
    assert exc.value.code == 2
    assert error in capsys.readouterr().err
    assert not bridge.calls


@pytest.mark.parametrize("role", ["consult", "review"])
def test_readonly_resume_defaults_to_opus(bridge, monkeypatch, role):
    monkeypatch.setattr(sys, "argv", ["bridge", role, "task", "--resume", "s1"])
    assert bridge.main() == 0
    argv = bridge.calls[0].argv
    assert argv[argv.index("--model") + 1] == "opus"
    assert argv[-2:] == ["--resume", "s1"]


def test_implement_models_have_identical_permissions_prompt_and_environment(bridge):
    for model in ("sonnet", "opus"):
        bridge.events[0]["model"] = f"claude-{model}-fake"
        assert bridge.run("implement", "same task", model=model) == 0
    sonnet, opus = bridge.calls
    # Only the model argument differs, including settings/tools and all restrictions.
    assert sonnet.argv[:3] == opus.argv[:3]
    assert sonnet.argv[4:] == opus.argv[4:]
    assert sonnet.kwargs == opus.kwargs
    assert sonnet.stdin.saved == opus.stdin.saved


@pytest.mark.parametrize("requested,observed", [("sonnet", "opus"), ("opus", "sonnet")])
def test_explicit_opposite_observed_family_fails(bridge, capsys, requested, observed):
    bridge.events[0]["model"] = f"claude-{observed}-fake"
    assert bridge.run("implement", "task", model=requested) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["requested_model"] == requested
    assert report["observed_model"] == f"claude-{observed}-fake"
    assert report["success"] is False
    assert len(bridge.calls) == 1


@pytest.mark.parametrize("requested", ["sonnet", "opus"])
@pytest.mark.parametrize("observed", [None, "claude-x-fake"])
def test_missing_or_unknown_observed_model_is_left_to_lead_verification(
    bridge, capsys, requested, observed
):
    # Documents the current contract only: the adapter keeps no model registry, so a
    # missing/unrecognised observation is NOT verified here; the lead checks family match.
    bridge.events[0]["model"] = observed
    assert bridge.run("implement", "task", model=requested) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["requested_model"] == requested
    assert report["observed_model"] == observed
    assert report["success"] is True
    assert len(bridge.calls) == 1  # No adapter retry or fallback.


# Hardcoded baselines: normal roles must stay byte-identical when maintenance is added.
# Fake argv/settings coverage only; this is not proof of live permission enforcement.
BASE_COMMON = (
    "Türkçe cevap ver. AGENTS.md ve docs/WORKFLOW.md ile ilgili spec/kod/testleri oku. "
    "Yalnız verilen görevi yap; kapsam dışına çıkman gerekirse dur ve raporla. "
    "STATE yazma, git yazma, başka ajan/CLI çağırma, kalıcı ajan config değiştirme. "
    "İzin/kota/kimlik hatasında tekrar veya başka yol deneme; dur ve raporla. "
)
ENV_DENY = ["Read(./.env)", "Read(./.env.*)", "Read(./**/.env)", "Read(./**/.env.*)"]
BASE_TEST_PERMISSIONS = [
    "Bash(cd backend)", "Bash(cd frontend)",
    "Bash(.venv/bin/pytest *)", "Bash(.venv/bin/ruff check *)", "Bash(.venv/bin/mypy *)",
    "Bash(npm test *)", "Bash(npm run lint *)", "Bash(npm run typecheck *)",
    "Bash(npm run build *)", "Bash(npm run check:contrast *)",
    "Bash(npm test)", "Bash(npm run lint)", "Bash(npm run typecheck)",
    "Bash(npm run build)", "Bash(npm run check:contrast)",
    "Bash(rtk test .venv/bin/pytest *)", "Bash(rtk recall *)",
]
IMPLEMENT_DENY = ENV_DENY + [
    "Edit(./STATE.md)", "Write(./STATE.md)",
    "Edit(./docs/ACCEPTED_RISKS.md)", "Write(./docs/ACCEPTED_RISKS.md)",
    "Edit(./.claude/**)", "Write(./.claude/**)",
    "Edit(./.opencode/**)", "Write(./.opencode/**)", "Edit(./.git/**)", "Write(./.git/**)",
]
MAINT_ALLOW = [
    "Read", "Grep", "Glob",
    "Edit(./.opencode/commands/devam.md)", "Edit(./.opencode/commands/oturumabasla.md)",
]
MAINT_DENY = ENV_DENY + [
    "Edit(./STATE.md)", "Edit(./docs/ACCEPTED_RISKS.md)",
    "Edit(./.claude/**)", "Edit(./.git/**)", "Edit(./.opencode/agents/**)",
]


def expected_argv(model, tools, allow, deny, disallowed):
    settings = {
        "disableAllHooks": True, "enabledPlugins": {}, "autoMemoryEnabled": False,
        "permissions": {"allow": allow, "deny": deny},
    }
    return [
        "claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose",
        "--setting-sources", "", "--settings", json.dumps(settings),
        "--permission-mode", "dontAsk", "--tools", tools,
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--disable-slash-commands", "--no-chrome", "--disallowedTools", disallowed,
    ]


NORMAL_BASELINE = {
    "implement": expected_argv(
        "sonnet", "Read,Grep,Glob,Edit,Write,Bash",
        ["Read", "Grep", "Glob", "Edit", "Write", *BASE_TEST_PERMISSIONS], IMPLEMENT_DENY,
        "Agent,Task,Skill,mcp__*",
    ),
    "consult": expected_argv("opus", "Read,Grep,Glob", ["Read", "Grep", "Glob"], ENV_DENY,
                             "Agent,Task,Skill,mcp__*,Bash,Edit,Write"),
    "review": expected_argv("opus", "Read,Grep,Glob", ["Read", "Grep", "Glob"], ENV_DENY,
                            "Agent,Task,Skill,mcp__*,Bash,Edit,Write"),
}


def test_common_text_unchanged(bridge):
    assert bridge.COMMON == BASE_COMMON


@pytest.mark.parametrize("role", ["implement", "consult", "review"])
def test_normal_roles_default_and_explicit_false_match_baseline(bridge, role):
    bridge.events[0]["model"] = "claude-sonnet-fake" if role == "implement" else None
    assert bridge.run(role, "same task") == 0
    assert bridge.run(role, "same task", maintain_commands=False) == 0
    default, explicit = bridge.calls
    assert default.argv == explicit.argv == NORMAL_BASELINE[role]
    assert default.kwargs == explicit.kwargs
    assert default.stdin.saved == explicit.stdin.saved
    assert bridge.command(role) == bridge.command(role, maintain_commands=False)
    assert bridge.command(role) == NORMAL_BASELINE[role]
    assert "--resume" not in default.argv
    assert default.stdin.saved.startswith(BASE_COMMON)
    assert bridge.MAINTENANCE_INSTRUCTION not in default.stdin.saved
    assert "Komut bakımı" not in default.stdin.saved
    if role == "implement":
        deny = json.loads(default.argv[default.argv.index("--settings") + 1])
        assert "Edit(./.opencode/**)" in deny["permissions"]["deny"]
        assert "Write(./.opencode/**)" in deny["permissions"]["deny"]
        assert "Yalnız görevde izin verilen dosyaları düzenle." in default.stdin.saved
    else:
        assert "Salt-okunur çalış." in default.stdin.saved


@pytest.mark.parametrize("role", ["implement", "consult", "review"])
def test_normal_resume_argv_unchanged(bridge, role):
    bridge.events[0]["model"] = "claude-opus-fake"
    assert bridge.run(role, "task", resume="s9", model="opus", maintain_commands=False) == 0
    base = NORMAL_BASELINE[role].copy()
    base[3] = "opus"
    assert bridge.calls[0].argv == [*base, "--resume", "s9"]


def test_maintenance_models_exact_permissions_and_prompt(bridge):
    for model in ("sonnet", "opus"):
        bridge.events[0]["model"] = f"claude-{model}-fake"
        assert bridge.run("implement", "Gövde görevi", model=model, maintain_commands=True) == 0
    sonnet, opus = bridge.calls
    for model, child in (("sonnet", sonnet), ("opus", opus)):
        assert child.argv == expected_argv(
            model, "Read,Grep,Glob,Edit", MAINT_ALLOW, MAINT_DENY,
            "Agent,Task,Skill,mcp__*,Bash,Write",
        )
        settings = json.loads(child.argv[child.argv.index("--settings") + 1])
        allow, deny = settings["permissions"]["allow"], settings["permissions"]["deny"]
        assert not any(x in {"Edit", "Write"} or x.startswith(("Bash", "Write")) for x in allow)
        assert "Edit(./.opencode/**)" not in deny  # Would kill the two narrow allows.
        assert "--resume" not in child.argv
        text = child.stdin.saved
        assert text.startswith(BASE_COMMON + bridge.MAINTENANCE_INSTRUCTION)
        assert "Gövde görevi" in text and "fixed read-only snapshot" in text
        assert "frontmatter unchanged" in text
        # Prompt policy only (no enforcement): no new shell templates/file refs/authority.
        assert "yeni !`...` shell template ekleme" in text
        assert "yeni @dosya referansı ekleme" in text
        assert "$ARGUMENTS kapsamını genişletme" in text
        assert "commit/push veya fetch yetkisini açık görev onayı" in text
        assert "mevcut fetch metni güncellenebilir" in text
        assert "test/lint" not in text and "Salt-okunur çalış." not in text
    assert sonnet.argv[4:] == opus.argv[4:]
    assert sonnet.kwargs == opus.kwargs
    assert sonnet.stdin.saved == opus.stdin.saved


@pytest.mark.parametrize("argv", [
    ["consult", "task", "--maintain-commands"],
    ["review", "task", "--maintain-commands"],
    ["consult", "task", "--maintain-commands", "--model", "opus"],
    ["implement", "task", "--maintain-commands", "--resume", "s1", "--model", "sonnet"],
    ["implement", "task", "--maintain-commands", "--resume", "s1"],
    ["implement", "task", "--maintain-commands", "--resume", ""],
    ["implement", "task", "--maint"],
    ["implement", "task", "--mod", "opus"],
    ["implement", "task", "--maintain-commands", "--log", "--resume", "s1"],
])
def test_maintenance_misuse_and_abbreviations_rejected_by_cli(
    bridge, monkeypatch, tmp_path, capsys, argv
):
    monkeypatch.setattr(bridge, "LOGS", tmp_path / "tmp" / "claude")
    monkeypatch.setattr(sys, "argv", ["bridge", *argv])
    with pytest.raises(SystemExit) as exc:
        bridge.main()
    assert exc.value.code == 2
    assert capsys.readouterr().err
    assert not bridge.calls
    assert not (tmp_path / "tmp").exists()


@pytest.mark.parametrize("role,resume", [
    ("consult", None), ("review", None), ("implement", "s1"), ("implement", ""),
    ("consult", "s1"),
])
def test_maintenance_direct_api_guard_before_git_and_provider(bridge, monkeypatch, role, resume):
    seen = []

    def git_context():
        seen.append("git")
        return "snapshot"

    monkeypatch.setattr(bridge, "git_context", git_context)
    with pytest.raises(ValueError, match="--maintain-commands"):
        bridge.run(role, "task", resume=resume, model="opus", maintain_commands=True)
    with pytest.raises(ValueError, match="--maintain-commands"):
        bridge.command(role, resume, "opus", maintain_commands=True)
    assert not seen and not bridge.calls


@pytest.mark.parametrize("use_log", [False, True])
@pytest.mark.parametrize("use_stdin", [False, True])
def test_maintenance_cli_happy_path(bridge, monkeypatch, tmp_path, capsys, use_log, use_stdin):
    bridge.events[0]["model"] = "claude-sonnet-fake"
    monkeypatch.setattr(bridge, "ROOT", tmp_path)
    monkeypatch.setattr(bridge, "LOGS", tmp_path / "tmp" / "claude")
    task = "Yalnız iki komut gövdesi"
    argv = ["bridge", "implement", "--maintain-commands"]
    if use_stdin:
        monkeypatch.setattr(sys, "stdin", io.StringIO(task))
    else:
        argv.insert(2, task)
    if not use_log:
        argv.append("--no-log")
    monkeypatch.setattr(sys, "argv", argv)
    assert bridge.main() == 0
    assert len(bridge.calls) == 1
    child = bridge.calls[0]
    assert child.argv == expected_argv(
        "sonnet", "Read,Grep,Glob,Edit", MAINT_ALLOW, MAINT_DENY,
        "Agent,Task,Skill,mcp__*,Bash,Write",
    )
    assert task in child.stdin.saved and task not in child.argv
    assert bridge.MAINTENANCE_INSTRUCTION in child.stdin.saved
    output = capsys.readouterr().out
    report = json.loads(output[output.index("{"):])
    assert report["success"] is True and report["requested_model"] == "sonnet"
    logs = list(bridge.LOGS.glob("*.jsonl")) if bridge.LOGS.exists() else []
    if use_log:
        assert len(logs) == 1 and f"tmp/claude/{logs[0].name}" in output
    else:
        assert not logs and "WATCH:" not in output


def test_maintenance_cli_opus_model(bridge, monkeypatch):
    bridge.events[0]["model"] = "claude-opus-fake"
    monkeypatch.setattr(sys, "argv", [
        "bridge", "implement", "task", "--maintain-commands", "--model", "opus",
    ])
    assert bridge.main() == 0
    assert bridge.calls[0].argv[:4] == ["claude", "-p", "--model", "opus"]
    assert bridge.calls[0].argv[bridge.calls[0].argv.index("--tools") + 1] == "Read,Grep,Glob,Edit"


@pytest.mark.parametrize("failure", ["denial", "mismatch", "exit"])
def test_maintenance_failure_is_not_success_and_not_retried(bridge, capsys, failure):
    if failure == "denial":
        bridge.events[-1]["permission_denials"] = [{"tool_name": "Edit"}]
    elif failure == "mismatch":
        bridge.events[0]["model"] = "claude-opus-fake"
    else:
        bridge.exit_code = 3
    assert bridge.run("implement", "task", maintain_commands=True) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["success"] is False
    if failure == "denial":
        assert report["permission_denial_details"] == [{"tool_name": "Edit"}]
    assert set(report) == {
        "role", "requested_model", "observed_model", "session_id", "exit_code", "success",
        "permission_denials", "permission_denial_details", "is_error", "result",
    }
    assert len(bridge.calls) == 1  # No adapter retry or fallback.


def test_git_snapshot_is_fixed_read_only(monkeypatch):
    module = load("claude-agent")
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout="snapshot")

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    assert "snapshot" in module.git_context()
    assert [x[0] for x in calls] == [
        ["git", "status", "--short"], ["git", "diff", "--no-ext-diff", "--no-textconv"]
    ]
    assert all(kwargs["encoding"] == "utf-8" for _, kwargs in calls)


def test_watcher_render_and_sigint_does_not_signal_worker(tmp_path):
    watcher = load("claude-watch")
    assert "Öneri ve gerekçe" in watcher.render(events()[1])
    assert "▸ Bash" in watcher.render(events()[1]) and "npm test" in watcher.render(events()[1])
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    script = scripts / "claude-watch.py"
    script.write_text((REPO / "scripts" / "claude-watch.py").read_text())
    log = tmp_path / "tmp" / "claude" / "sample.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps(events()[1]) + "\n")
    before = log.read_bytes()
    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    observer = subprocess.Popen(
        [sys.executable, str(script), "tmp/claude/sample.jsonl"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        assert observer.stdout is not None
        assert "Öneri" in observer.stdout.readline()
        observer.send_signal(signal.SIGINT)
        observer.wait(timeout=5)
        assert observer.returncode == 0 and worker.poll() is None
        assert log.read_bytes() == before
    finally:
        if observer.poll() is None:
            observer.terminate()
        observer.wait(timeout=5)
        worker.terminate()
        worker.wait(timeout=5)


def watcher_process(tmp_path, *args):
    scripts = tmp_path / "scripts"
    scripts.mkdir(exist_ok=True)
    script = scripts / "claude-watch.py"
    script.write_text((REPO / "scripts" / "claude-watch.py").read_text())
    return subprocess.Popen(
        [sys.executable, str(script), *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )


def read_until(observer, needle, timeout=10):
    """Read stdout lines until one contains needle; bounded by a reader thread."""
    seen = []

    def reader():
        assert observer.stdout is not None
        for line in observer.stdout:
            seen.append(line)
            if needle in line:
                return

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    thread.join(timeout)
    assert seen and needle in seen[-1], f"{needle!r} not seen in {seen!r}"
    return seen


def write_log(tmp_path, name, *items, complete=True):
    log = tmp_path / "tmp" / "claude" / name
    log.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(item) + "\n" for item in items)
    log.write_text(text if complete else text.rstrip("\n"))
    return log


def text_event(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def stop(observer):
    if observer.poll() is None:
        observer.send_signal(signal.SIGINT)
    observer.wait(timeout=5)
    for stream in (observer.stdout, observer.stderr):
        if stream is not None:
            stream.close()


def test_follow_latest_waits_without_creating_then_picks_new_log(tmp_path):
    observer = watcher_process(tmp_path, "--follow-latest")
    try:
        read_until(observer, "bekleniyor")
        assert not (tmp_path / "tmp").exists()
        write_log(tmp_path, "20260101-000001-000000-1.jsonl", text_event("ilk gorev"))
        read_until(observer, "ilk gorev")
        assert observer.poll() is None
    finally:
        stop(observer)
    assert observer.returncode == 0


def test_follow_latest_startup_picks_newest_and_ignores_old_append(tmp_path):
    old = write_log(tmp_path, "20260101-000001-000000-1.jsonl", text_event("eski"))
    write_log(tmp_path, "20260101-000002-000000-2.jsonl", text_event("yeni"))
    observer = watcher_process(tmp_path, "--follow-latest")
    try:
        lines = read_until(observer, "yeni")
        assert "eski" not in "".join(lines)
        assert "20260101-000002-000000-2.jsonl" in lines[0]
        with old.open("a") as handle:
            handle.write(json.dumps(text_event("eski ek")) + "\n")
        os.utime(old, (time.time() + 100, time.time() + 100))
        write_log(tmp_path, "20260101-000003-000000-3.jsonl", text_event("ucuncu"))
        lines = read_until(observer, "ucuncu")
        assert "eski ek" not in "".join(lines)
    finally:
        stop(observer)


def test_follow_latest_stays_open_after_result_and_switches_with_partial_buffer(tmp_path):
    write_log(tmp_path, "20260101-000001-000000-1.jsonl", *events()[1:])
    observer = watcher_process(tmp_path, "--follow-latest")
    try:
        lines = read_until(observer, "bekleniyor")
        assert "must-fix yok" in "".join(lines)
        write_log(tmp_path, "20260101-000002-000000-2.jsonl", text_event("ikinci"),
                  complete=False)
        partial = tmp_path / "tmp" / "claude" / "20260101-000002-000000-2.jsonl"
        partial.write_text(partial.read_text() + "\n" + json.dumps(text_event("yarim"))[:10])
        read_until(observer, "ikinci")
        # Switch away from an unfinished log with a partial line; the buffer must reset.
        write_log(tmp_path, "20260101-000003-000000-3.jsonl", text_event("ucuncu"))
        lines = read_until(observer, "ucuncu")
        assert '{"type": "assi' not in "".join(lines)
        assert observer.poll() is None
    finally:
        stop(observer)
    assert observer.returncode == 0


def test_follow_latest_sigint_does_not_signal_worker(tmp_path):
    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    observer = watcher_process(tmp_path, "--follow-latest")
    try:
        read_until(observer, "bekleniyor")
        observer.send_signal(signal.SIGINT)
        observer.wait(timeout=5)
        assert observer.returncode == 0 and worker.poll() is None
        assert not (tmp_path / "tmp").exists()
    finally:
        stop(observer)
        worker.terminate()
        worker.wait(timeout=5)


def test_legacy_single_log_exits_on_result(tmp_path):
    write_log(tmp_path, "sample.jsonl", *events()[1:])
    observer = watcher_process(tmp_path, "tmp/claude/sample.jsonl")
    try:
        assert observer.wait(timeout=10) == 0
        assert observer.stdout is not None and "must-fix yok" in observer.stdout.read()
    finally:
        stop(observer)


CLEAN_FINAL = {"type": "result", "subtype": "success", "is_error": False,
               "result": "temiz sonuc", "duration_ms": 1000}
DENIALS = [
    {"type": "system", "subtype": "permission_denied", "tool": "Bash"},
    {"type": "user", "permission_denials": [{"tool_name": "Bash"}]},
]


@pytest.mark.parametrize("denial", DENIALS)
def test_single_watcher_earlier_denial_makes_clean_final_fail(tmp_path, denial):
    write_log(tmp_path, "sample.jsonl", events()[0], denial, CLEAN_FINAL)
    observer = watcher_process(tmp_path, "tmp/claude/sample.jsonl")
    try:
        assert observer.wait(timeout=10) == 1
        assert observer.stdout is not None
        out = observer.stdout.read()
        assert "BİTTİ ✗" in out and "BİTTİ ✓" not in out
    finally:
        stop(observer)


def test_follow_latest_denial_does_not_leak_into_next_clean_log(tmp_path):
    write_log(tmp_path, "20260101-000001-000000-1.jsonl", DENIALS[0], CLEAN_FINAL)
    observer = watcher_process(tmp_path, "--follow-latest")
    try:
        lines = read_until(observer, "bekleniyor")
        assert "BİTTİ ✗" in "".join(lines) and "BİTTİ ✓" not in "".join(lines)
        write_log(tmp_path, "20260101-000002-000000-2.jsonl", CLEAN_FINAL)
        lines = read_until(observer, "BİTTİ ✓")
        assert "BİTTİ ✗" not in "".join(lines)
        write_log(tmp_path, "20260101-000003-000000-3.jsonl", text_event("devam"))
        read_until(observer, "devam")
        assert observer.poll() is None
    finally:
        stop(observer)
    assert observer.returncode == 0


def test_watcher_survives_null_or_wrong_type_tool_paths(tmp_path):
    watcher = load("claude-watch")
    bad = [
        {"type": "tool_use", "id": "a", "name": "Read", "input": {"file_path": None}},
        {"type": "tool_use", "id": "b", "name": "Edit", "input": {"file_path": 7}},
        {"type": "tool_use", "id": "c", "name": "Grep", "input": {"pattern": "x", "path": None}},
        {"type": "tool_use", "id": "d", "name": "Glob", "input": {"pattern": "x", "path": 3}},
        {"type": "tool_use", "id": "e", "name": "Bash", "input": {"command": None}},
        {"type": "tool_use", "id": "f", "name": "Grep", "input": {"pattern": ["x"]}},
    ]
    assert watcher.render({"type": "assistant", "message": {"content": bad}})
    write_log(tmp_path, "sample.jsonl",
              {"type": "assistant", "message": {"content": bad}}, CLEAN_FINAL)
    observer = watcher_process(tmp_path, "tmp/claude/sample.jsonl")
    try:
        assert observer.wait(timeout=10) == 0
        assert observer.stdout is not None and "temiz sonuc" in observer.stdout.read()
    finally:
        stop(observer)


def test_implement_may_shorten_pytest_with_rtk_but_readonly_roles_may_not(bridge):
    for role in ("implement", "consult"):
        bridge.events[0]["model"] = "claude-sonnet-fake" if role == "implement" else None
        assert bridge.run(role, "task") == 0
    implement, consult = bridge.calls
    allow = json.loads(implement.argv[implement.argv.index("--settings") + 1])
    assert {"Bash(rtk test .venv/bin/pytest *)", "Bash(rtk recall *)"} <= set(
        allow["permissions"]["allow"])
    assert not any(x.startswith("Bash(rtk") and "pytest" not in x and "recall" not in x
                   for x in allow["permissions"]["allow"])
    assert "rtk test .venv/bin/pytest" in implement.stdin.saved
    assert "rtk yoksa doğrudan" not in implement.stdin.saved
    assert "PATH üzerinde bulunmalıdır" in implement.stdin.saved
    assert "Yalnız rtk komutu bulunamadığında çıplak" in implement.stdin.saved
    assert "yeniden deneme" in implement.stdin.saved
    readonly = json.loads(consult.argv[consult.argv.index("--settings") + 1])
    assert not any("rtk" in x for x in readonly["permissions"]["allow"])
    assert "rtk" not in consult.stdin.saved


def test_cli_logs_by_default_and_no_log_opts_out(bridge, monkeypatch, capsys):
    bridge.events[0]["model"] = "claude-sonnet-fake"
    monkeypatch.setattr(sys, "argv", ["bridge", "implement", "task"])
    assert bridge.main() == 0
    logs = list(bridge.LOGS.glob("*.jsonl"))
    assert len(logs) == 1 and f"WATCH: bash scripts/claude-watch.sh tmp/claude/{logs[0].name}" \
        in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["bridge", "implement", "task", "--no-log"])
    assert bridge.main() == 0
    assert len(list(bridge.LOGS.glob("*.jsonl"))) == 1
    assert "WATCH:" not in capsys.readouterr().out


def test_cli_log_and_no_log_together_rejected(bridge, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["bridge", "implement", "task", "--log", "--no-log"])
    with pytest.raises(SystemExit) as exc:
        bridge.main()
    assert exc.value.code == 2 and "mutually exclusive" in capsys.readouterr().err
    assert not bridge.calls and not bridge.LOGS.exists()


def test_watcher_summarises_tools_hides_noise_and_trims_results():
    watcher = load("claude-watch")
    assert watcher.render({"type": "rate_limit_event"}) is None
    assert watcher.render({"type": "system", "subtype": "hook_started"}) is None
    init = watcher.render(
        {"type": "system", "subtype": "init", "model": "claude-x", "tools": ["A"] * 50}
    )
    assert "claude-x" in init and "tools" not in init
    read = {"type": "tool_use", "id": "r1", "name": "Read",
            "input": {"file_path": str(watcher.ROOT / "backend" / "app.py")}}
    assert "▸ Read" in watcher.render({"type": "assistant", "message": {"content": [read]}})
    assert "backend/app.py" in watcher.render({"type": "assistant", "message": {"content": [read]}})
    body = "\n".join(f"line {i}" for i in range(400))
    ok = watcher.render({"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "r1", "content": body}]}})
    assert "400 satır" in ok and "line 399" not in ok
    bash = {"type": "tool_use", "id": "b1", "name": "Bash", "input": {"command": "npm test"}}
    watcher.render({"type": "assistant", "message": {"content": [bash]}})
    err = watcher.render({"type": "user", "message": {"content": [{
        "type": "tool_result", "tool_use_id": "b1", "is_error": True,
        "content": [{"type": "text", "text": body}]}]}})
    assert "✗" in err and "line 399" in err and "line 0\n" not in err
    done = watcher.render({"type": "result", "is_error": False, "duration_ms": 252000,
                           "num_turns": 31, "result": "özet"})
    assert "BİTTİ ✓" in done and "4m12s" in done and "31 tur" in done and "özet" in done


@pytest.mark.parametrize("args", [[], ["--follow-latest", "tmp/claude/x.jsonl"]])
def test_watcher_requires_exactly_one_selection(tmp_path, args):
    observer = watcher_process(tmp_path, *args)
    try:
        assert observer.wait(timeout=10) == 2
        assert observer.stderr is not None and "--follow-latest" in observer.stderr.read()
    finally:
        stop(observer)



@pytest.fixture
def npm_repo(bridge, monkeypatch, tmp_path):
    """Fake repo at bridge.ROOT with a fake git status and a fake npm that records calls."""
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "package.json").write_text(json.dumps({
        "dependencies": {"react-router-dom": "^7.18.5"}, "devDependencies": {"vite": "^7.3.1"},
    }))
    (frontend / "package-lock.json").write_text(json.dumps({"packages": {
        "node_modules/react-router-dom": {"version": "7.18.5"},
        "node_modules/vite": {"version": "7.3.1"},
    }}))
    for f in frontend.iterdir():
        f.chmod(0o644)
    # waits: scripted results of successive npm wait() calls (exit code, "timeout" or an
    # exception instance); log: ordered npm process events (+ os.replace when spied).
    state: dict[str, Any] = {"dirty": set(), "npm": [], "extra_write": None,
                             "skip_version": False, "waits": [], "log": [],
                             "spawn_interrupt": False}

    def fake_run(argv, **kwargs):
        assert argv[0] == "git" and kwargs["cwd"] == tmp_path
        out = "".join(f" M {p}\0" for p in sorted(state["dirty"]))
        return subprocess.CompletedProcess(argv, 0, out, "")

    class FakeNpm:
        def __init__(self, argv, **kwargs):
            state["npm"].append((argv, kwargs))
            state["log"].append("spawn")
            self.argv, self.returncode = argv, None
            lock = json.loads((frontend / "package-lock.json").read_text())
            for spec in [a for a in argv if "@" in a[1:]]:
                name, _, version = spec.rpartition("@")
                # skip_version: npm resolved something other than the approved version.
                lock["packages"][f"node_modules/{name}"] = {
                    "version": "9.9.9" if state["skip_version"] else version}
            # Only the lock is written; package.json stays byte-identical in this fake.
            (frontend / "package-lock.json").write_text(json.dumps(lock))
            state["dirty"].add("frontend/package-lock.json")
            if state["extra_write"]:
                (tmp_path / state["extra_write"]).write_text("user/npm data")
                state["dirty"].add(state["extra_write"])
            if state["spawn_interrupt"]:  # Started, but the handle never reached the adapter.
                raise KeyboardInterrupt

        def wait(self, timeout=None):
            state["log"].append(f"wait({timeout})")
            action = state["waits"].pop(0) if state["waits"] else 0
            if isinstance(action, BaseException):
                raise action
            if action == "timeout":
                raise subprocess.TimeoutExpired(self.argv, timeout)
            self.returncode = action
            state["log"].append(f"exit {action}")
            return action

        def terminate(self):
            state["log"].append("terminate")

        def kill(self):
            state["log"].append("kill")

    claude_popen = bridge.subprocess.Popen  # The bridge fixture's fake Claude child.

    def popen(argv, **kwargs):
        return FakeNpm(argv, **kwargs) if argv[0] == "npm" else claude_popen(argv, **kwargs)

    monkeypatch.setattr(bridge.subprocess, "run", fake_run)
    monkeypatch.setattr(bridge.subprocess, "Popen", popen)
    return state


def test_npm_update_runs_in_fixed_frontend_target_from_any_cwd(
    bridge, npm_repo, monkeypatch, tmp_path
):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)  # A wrong working directory must not change the target.
    bridge.events[0]["model"] = "claude-sonnet-fake"
    assert bridge.run("implement", "Yama", npm_updates=["vite@7.3.2"]) == 0
    (argv, kwargs), = npm_repo["npm"]
    frontend = tmp_path / "frontend"
    assert argv == ["npm", "install", "--prefix", str(frontend), "--package-lock-only",
                    "--ignore-scripts", "--no-audit", "--no-fund", "vite@7.3.2"]
    assert kwargs["cwd"] == frontend
    assert not (tmp_path / "package.json").exists() and not (elsewhere / "package.json").exists()
    assert "npm güncelleme modu" in bridge.calls[0].stdin.saved


def test_npm_update_keeps_normal_claude_permissions(bridge, npm_repo):
    bridge.events[0]["model"] = "claude-sonnet-fake"
    assert bridge.run("implement", "Yama", npm_updates=["vite@7.3.2"]) == 0
    assert bridge.calls[0].argv == NORMAL_BASELINE["implement"]
    allow = json.loads(bridge.calls[0].argv[bridge.calls[0].argv.index("--settings") + 1])[
        "permissions"]["allow"]
    assert not any("npm install" in x or "uv " in x or "audit" in x for x in allow)


def test_npm_update_with_resume_is_rejected_and_normal_resume_unchanged(bridge, npm_repo):
    with pytest.raises(ValueError, match="--npm-update"):
        bridge.run("implement", "t", resume="s1", model="sonnet", npm_updates=["vite@7.3.2"])
    assert not npm_repo["npm"] and not bridge.calls
    bridge.events[0]["model"] = "claude-sonnet-fake"
    assert bridge.run("implement", "t", resume="s1", model="sonnet") == 0
    assert bridge.calls[0].argv == [*NORMAL_BASELINE["implement"], "--resume", "s1"]


@pytest.mark.parametrize("spec", [
    "vite", "vite@^7.3.2", "vite@~7.3.2", "vite@7.3", "vite@latest", "vite@7.*", "vite@>=7.0.0",
    "vite@7.3.2 lodash@1.0.0", "vite@7.3.2;rm", "--prefix=/", "-g@1.0.0", "Vite@7.3.2",
    "vite@7.3.2 --global", "../vite@7.3.2", "fastapi==0.165.2", "",
])
def test_npm_update_rejects_non_exact_specs_before_anything(bridge, npm_repo, spec):
    with pytest.raises(ValueError, match="--npm-update"):
        bridge.run("implement", "task", npm_updates=[spec])
    assert not npm_repo["npm"] and not bridge.calls


def test_npm_update_only_for_approved_direct_dependency(bridge, npm_repo):
    with pytest.raises(ValueError, match="direct frontend dependency"):
        bridge.run("implement", "task", npm_updates=["lodash@4.17.21"])
    assert not npm_repo["npm"] and not bridge.calls


@pytest.mark.parametrize("breakage", ["no-frontend", "symlink-frontend", "no-lock", "dirty"])
def test_npm_update_unverifiable_target_writes_nothing(bridge, npm_repo, tmp_path, breakage):
    frontend = tmp_path / "frontend"
    if breakage == "no-frontend":
        for f in frontend.iterdir():
            f.unlink()
        frontend.rmdir()
    elif breakage == "symlink-frontend":
        real = tmp_path / "real-frontend"
        frontend.rename(real)
        frontend.symlink_to(real)
    elif breakage == "no-lock":
        (frontend / "package-lock.json").unlink()
    else:
        npm_repo["dirty"].add("frontend/package.json")  # Pending user change is preserved.
    with pytest.raises(ValueError, match="--npm-update"):
        bridge.run("implement", "task", npm_updates=["vite@7.3.2"])
    assert not npm_repo["npm"] and not bridge.calls


def test_npm_update_unexpected_path_stops_before_claude(bridge, npm_repo):
    npm_repo["extra_write"] = "package-lock.json"  # e.g. npm wrote at the repo root.
    with pytest.raises(ValueError, match="unexpected paths"):
        bridge.run("implement", "task", npm_updates=["vite@7.3.2"])
    assert not bridge.calls


def test_npm_update_wrong_resulting_version_stops_before_claude(bridge, npm_repo):
    npm_repo["skip_version"] = True  # npm resolved something other than the approved version.
    with pytest.raises(ValueError, match="is not 7.3.2"):
        bridge.run("implement", "task", npm_updates=["vite@7.3.2"])
    assert not bridge.calls


@pytest.mark.parametrize("argv", [
    ["consult", "task", "--npm-update", "vite@7.3.2"],
    ["review", "task", "--npm-update", "vite@7.3.2"],
    ["implement", "task", "--maintain-commands", "--npm-update", "vite@7.3.2"],
    ["implement", "task", "--resume", "s1", "--model", "sonnet", "--npm-update", "vite@7.3.2"],
    ["implement", "task", "--npm-update", "vite@latest"],
    ["implement", "task", "--npm", "vite@7.3.2"],
    ["implement", "task", "--update-dep", "vite@7.3.2"],
])
def test_npm_update_misuse_rejected_by_cli(bridge, npm_repo, monkeypatch, tmp_path, argv):
    monkeypatch.setattr(sys, "argv", ["bridge", *argv])
    with pytest.raises(SystemExit) as exc:
        bridge.main()
    assert exc.value.code == 2
    assert not npm_repo["npm"] and not bridge.calls and not (tmp_path / "tmp").exists()


def test_npm_update_cli_happy_path(bridge, npm_repo, monkeypatch):
    bridge.events[0]["model"] = "claude-sonnet-fake"
    monkeypatch.setattr(sys, "argv", [
        "bridge", "implement", "task", "--no-log",
        "--npm-update", "vite@7.3.2", "--npm-update", "react-router-dom@7.18.6",
    ])
    assert bridge.main() == 0
    (argv, _), = npm_repo["npm"]
    assert argv[-2:] == ["vite@7.3.2", "react-router-dom@7.18.6"]
    assert bridge.calls[0].argv == NORMAL_BASELINE["implement"]


def _frontend_state(tmp_path):
    return {p.name: (p.read_bytes(), stat.S_IMODE(p.stat().st_mode))
            for p in (tmp_path / "frontend").iterdir()}


@pytest.mark.parametrize("failure,error,match", [
    ("npm-error", subprocess.CalledProcessError, None),
    ("wrong-lock", ValueError, "is not 7.3.2"),
    ("unexpected-path", ValueError, "unexpected paths"),
])
def test_npm_update_failure_restores_only_changed_file(
    bridge, npm_repo, monkeypatch, tmp_path, failure, error, match
):
    before = _frontend_state(tmp_path)
    replaced = []
    real_replace = os.replace

    def spy(src, dst):
        replaced.append(Path(dst).name)
        real_replace(src, dst)

    monkeypatch.setattr(bridge.os, "replace", spy)
    if failure == "npm-error":  # npm wrote the lock, then failed.
        npm_repo["waits"] = [1]
    elif failure == "wrong-lock":
        npm_repo["skip_version"] = True
    else:
        npm_repo["extra_write"] = "package-lock.json"  # npm also wrote at the repo root.
    with pytest.raises(error, match=match):
        bridge.run("implement", "task", npm_updates=["vite@7.3.2"])
    # Bytes and modes restored, no temp leftovers, clean manifest not rewritten.
    assert _frontend_state(tmp_path) == before
    assert replaced == ["package-lock.json"]
    assert not bridge.calls and len(npm_repo["npm"]) == 1
    if failure == "unexpected-path":
        assert (tmp_path / "package-lock.json").read_text() == "user/npm data"


def test_npm_update_rollback_failure_names_file_without_retry(
    bridge, npm_repo, monkeypatch, tmp_path
):
    npm_repo["waits"] = [1]
    attempts = []

    def broken(src, dst):
        attempts.append(Path(dst).name)
        raise OSError("disk full")

    monkeypatch.setattr(bridge.os, "replace", broken)
    with pytest.raises(ValueError, match="may remain changed: frontend/package-lock.json") as exc:
        bridge.run("implement", "task", npm_updates=["vite@7.3.2"])
    assert isinstance(exc.value.__cause__, subprocess.CalledProcessError)
    assert attempts == ["package-lock.json"]  # One attempt; manifest untouched.
    frontend = tmp_path / "frontend"
    assert sorted(p.name for p in frontend.iterdir()) == ["package-lock.json", "package.json"]
    assert '"version": "7.3.2"' in (frontend / "package-lock.json").read_text()
    assert not bridge.calls and len(npm_repo["npm"]) == 1


def _spy_replace(bridge, monkeypatch, npm_repo):
    real_replace = os.replace

    def spy(src, dst):
        npm_repo["log"].append(f"replace {Path(dst).name}")
        real_replace(src, dst)

    monkeypatch.setattr(bridge.os, "replace", spy)


@pytest.mark.parametrize("waits,stop_log", [
    # Ctrl+C during wait; terminate, then exit is confirmed.
    (["terminated"], ["terminate", "wait(T)", "exit -15"]),
    # terminate not enough within the bound; kill, then exit is confirmed.
    (["timeout", "killed"], ["terminate", "wait(T)", "kill", "wait(T)", "exit -9"]),
])
def test_npm_interrupt_rolls_back_only_after_confirmed_exit(
    bridge, npm_repo, monkeypatch, tmp_path, waits, stop_log
):
    before = _frontend_state(tmp_path)
    _spy_replace(bridge, monkeypatch, npm_repo)
    codes = {"terminated": -15, "killed": -9}
    npm_repo["waits"] = [KeyboardInterrupt(), *(codes.get(w, w) for w in waits)]
    with pytest.raises(KeyboardInterrupt):
        bridge.run("implement", "task", npm_updates=["vite@7.3.2"])
    t = bridge.NPM_STOP_TIMEOUT
    expected = ["spawn", "wait(None)", *(e.replace("(T)", f"({t})") for e in stop_log),
                "replace package-lock.json"]
    assert npm_repo["log"] == expected  # Rollback strictly after the confirmed exit.
    assert _frontend_state(tmp_path) == before
    assert not bridge.calls


@pytest.mark.parametrize("case", ["kill-timeout", "second-interrupt", "spawn-interrupt"])
def test_npm_unconfirmed_exit_reports_both_files_without_rollback_or_claude(
    bridge, npm_repo, monkeypatch, tmp_path, case
):
    _spy_replace(bridge, monkeypatch, npm_repo)
    contexts: list[str] = []

    def context():
        contexts.append("read")
        return "snapshot"

    monkeypatch.setattr(bridge, "git_context", context)
    if case == "kill-timeout":
        npm_repo["waits"] = [KeyboardInterrupt(), "timeout", "timeout"]
    elif case == "second-interrupt":
        npm_repo["waits"] = [KeyboardInterrupt(), KeyboardInterrupt()]
    else:
        npm_repo["spawn_interrupt"] = True
    with pytest.raises(ValueError, match="not confirmed") as exc:
        bridge.run("implement", "task", npm_updates=["vite@7.3.2"])
    assert "frontend/package.json, frontend/package-lock.json" in str(exc.value)
    assert not any(e.startswith("replace") for e in npm_repo["log"])  # No rollback.
    assert '"version": "7.3.2"' in (tmp_path / "frontend" / "package-lock.json").read_text()
    assert not contexts and not bridge.calls and len(npm_repo["npm"]) == 1


def test_npm_unconfirmed_exit_cli_fails_without_claude(bridge, npm_repo, monkeypatch, capsys):
    npm_repo["waits"] = [KeyboardInterrupt(), "timeout", "timeout"]
    monkeypatch.setattr(sys, "argv", ["bridge", "implement", "task", "--no-log",
                                      "--npm-update", "vite@7.3.2"])
    assert bridge.main() == 1
    assert "may remain changed: frontend/package.json" in capsys.readouterr().err
    assert not bridge.calls


def test_provider_error_after_verified_npm_patch_keeps_patch_and_fails(
    bridge, npm_repo, monkeypatch, tmp_path, capsys
):
    lock = tmp_path / "frontend" / "package-lock.json"
    # git_context reads the snapshot after the verified patch; Claude receives it.
    monkeypatch.setattr(bridge, "git_context", lambda: "snapshot " + lock.read_text())
    replaced: list[str] = []
    monkeypatch.setattr(bridge.os, "replace", lambda src, dst: replaced.append(dst))
    bridge.events[0]["model"] = "claude-sonnet-fake"
    bridge.exit_code = 7
    assert bridge.run("implement", "Yama", npm_updates=["vite@7.3.2"]) == 1
    assert json.loads(capsys.readouterr().out)["success"] is False
    assert '"version": "7.3.2"' in lock.read_text() and not replaced
    assert '"version": "7.3.2"' in bridge.calls[0].stdin.saved
    assert len(npm_repo["npm"]) == 1 and len(bridge.calls) == 1


def _target_filter():
    text = (REPO / "scripts" / "py-audit.sh").read_text(encoding="utf-8")
    body = text.split("# BEGIN TARGET FILTER", 1)[1].split("# END TARGET FILTER", 1)[0]
    return body.split("<<'PY'\n", 1)[1].rsplit("\nPY\n", 1)[0]


def _filter(tmp_path, runtime, dev="", dockerfile=None):
    docker = tmp_path / "Dockerfile"
    docker.write_text(dockerfile if dockerfile is not None else (REPO / "Dockerfile").read_text())
    files = [tmp_path / n for n in ("rt.txt", "dev.txt", "rt-out.txt", "dev-out.txt")]
    files[0].write_text(runtime)
    files[1].write_text(dev)
    result = subprocess.run(
        [sys.executable, "-I", "-c", _target_filter(), str(docker), *map(str, files)],
        capture_output=True, text=True,
    )
    out = files[2].read_text() if files[2].exists() else None
    return result, out, files[3].read_text() if files[3].exists() else None


H = " \\\n    --hash=sha256:" + "a" * 64 + "\n"


def test_py_audit_target_is_docker_python_not_host(tmp_path):
    runtime = (
        "# header\n"
        f"typing-extensions==4.16.0 ; python_full_version < '3.13'{H}"
        f"brotli==1.2.1 ; implementation_name == 'cpython' and sys_platform != 'ios'{H}"
        f"brotlicffi==1.2.1.0 ; implementation_name != 'cpython'{H}"
        f"colorama==0.4.6 ; sys_platform == 'win32'{H}"
        f"uvloop==0.23.0 ; sys_platform != 'win32'{H}"
        f"exceptiongroup==1.3.0 ; python_full_version < '3.11'{H}"
        f"pycparser==2.23 ; implementation_name != 'PyPy'{H}"
        f"a==1.0 ; python_full_version >= '3.12' and python_version == '3.12'{H}"
        f"b==1.0 ; (platform_machine != 's390x' and os_name == 'posix') or "
        f"sys_platform == 'win32'{H}"
        f"d==1.0 ; python_version > '3.12'{H}"
    )
    dev = f"typing-extensions==4.16.0{H}pytest==9.2.0{H}"
    result, out, dev_out = _filter(tmp_path, runtime, dev)
    assert result.returncode == 0, result.stderr
    names = [line.split("==")[0] for line in out.splitlines()]
    # Kept even when the scanning interpreter itself is 3.13+.
    assert names == ["typing-extensions", "brotli", "uvloop", "pycparser", "a", "b"]
    assert all(";" not in line and "--hash=sha256:" in line for line in out.splitlines())
    assert [line.split("==")[0] for line in dev_out.splitlines()] == ["pytest"]
    assert "Linux CPython 3.12" in result.stdout
    assert "--no-dev --extra container" in result.stdout


@pytest.mark.parametrize("runtime,dockerfile", [
    (f"x==1.0 ; python_full_version < '3.12.4'{H}", None),
    (f"x==1.0 ; platform_machine == 'x86_64'{H}", None),
    # Intermediate 3.12 patch conditions and patch equality.
    (f"x==1.0 ; python_full_version >= '3.12.1'{H}", None),
    (f"x==1.0 ; python_full_version == '3.12.4'{H}", None),
    (f"x==1.0 ; python_full_version == '3.12'{H}", None),
    (f"x==1.0 ; python_full_version > '3.12'{H}", None),
    (f"x==1.0 ; python_full_version <= '3.12'{H}", None),
    # Unknown platform information, even when combined with a decidable branch.
    (f"x==1.0 ; platform_release >= '6.0'{H}", None),
    (f"x==1.0 ; platform_version == ''{H}", None),
    (f"x==1.0 ; sys_platform == 'win32' and platform_release == ''{H}", None),
    (f"x==1.0 ; platform_machine in 'x86_64 aarch64'{H}", None),
    (f"x==1.0 ; extra == 'dev'{H}", None),
    (f"x==1.0 ; python_full_version < '3.13'{H}y==1.0 ; implementation_version >= '3'{H}",
     None),
    (f"x==1.0{H}", "FROM python:3.12-slim\n"),
    (f"x==1.0{H}", "FROM node:24 AS runtime\n"),
    ("# empty\n", None),
])
def test_py_audit_unverifiable_target_fails(tmp_path, runtime, dockerfile):
    result, out, dev_out = _filter(tmp_path, runtime, dockerfile=dockerfile)
    assert result.returncode != 0 and out is None and dev_out is None


def test_py_audit_unresolved_dev_condition_writes_nothing(tmp_path):
    result, out, dev_out = _filter(tmp_path, f"x==1.0{H}", f"y==1.0 ; platform_version > ''{H}")
    assert result.returncode != 0 and out is None and dev_out is None


def test_py_audit_rejects_arguments_and_reports_unverified():
    result = subprocess.run(["bash", str(REPO / "scripts" / "py-audit.sh"), "x"],
                            capture_output=True, text=True)
    assert result.returncode == 2
    text = (REPO / "scripts" / "py-audit.sh").read_text(encoding="utf-8")
    assert "--no-dev --extra" in text and "uv export --directory backend --locked" in text
    assert "sonuç temiz sayılmaz" in text


def test_lead_audit_permissions_are_exact():
    text = (REPO / ".opencode" / "agents" / "lead.md").read_text(encoding="utf-8")
    for rule in ('"npm ci": allow', '"npm audit --package-lock-only --json": allow',
                 '"npm audit --package-lock-only --omit=dev --json": allow',
                 '"bash scripts/py-audit.sh": allow'):
        assert rule in text
    assert "npm install" not in text and "audit fix" not in text
