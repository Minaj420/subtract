"""Tests for scripts/lead-git.sh and the lead's bash permissions.

No real push or PR: ``origin`` is a GitHub-style URL rewritten to a local bare repo via
``url.<path>.insteadOf``, and ``gh`` is a fake on PATH that only records its argv.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "lead-git.sh"
LEAD = ROOT / ".opencode" / "agents" / "lead.md"
GH_URL = "git@github.com:owner/repo.git"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    bare = tmp_path / "origin.git"
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t@example.invalid"),
                 ("commit.gpgsign", "false"), ("remote.origin.url", GH_URL),
                 (f"url.{bare}.insteadOf", GH_URL)):
        git(work, "config", k, v)
    (work / "scripts").mkdir()
    shutil.copy(SCRIPT, work / "scripts" / "lead-git.sh")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "init")
    git(work, "push", "-q", "origin", "main")
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    gh = fakebin / "gh"
    # Records every call (one arg per line, calls separated by '@@'); `label list`
    # prints the names listed in $FAKE_GH_LABELS. `issue view` fails if $FAKE_GH_VIEW_FAIL
    # exists, else prints $FAKE_GH_VIEW or the canonical issue URL of the asked number.
    gh.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" "@@" >> "$FAKE_GH_LOG"\n'
        'if [ "$1 $2" = "label list" ] && [ -f "$FAKE_GH_LABELS" ]; then\n'
        '  cat "$FAKE_GH_LABELS"\nfi\n'
        'if [ "$1 $2" = "issue view" ]; then\n'
        '  [ -f "$FAKE_GH_VIEW_FAIL" ] && exit 1\n'
        '  if [ -f "$FAKE_GH_VIEW" ]; then cat "$FAKE_GH_VIEW"\n'
        '  else printf "https://github.com/owner/repo/issues/%s\\n" "$3"; fi\nfi\n'
    )
    gh.chmod(0o755)
    return work


def run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PATH"] = f"{repo.parent / 'bin'}{os.pathsep}{env['PATH']}"
    env["FAKE_GH_LOG"] = str(repo.parent / "gh.log")
    env["FAKE_GH_LABELS"] = str(repo.parent / "labels.txt")
    env["FAKE_GH_VIEW"] = str(repo.parent / "view.txt")
    env["FAKE_GH_VIEW_FAIL"] = str(repo.parent / "view_fail")
    return subprocess.run(
        ["bash", "scripts/lead-git.sh", *args], cwd=repo, env=env,
        capture_output=True, text=True,
    )


def gh_calls(repo: Path) -> list[list[str]]:
    log = repo.parent / "gh.log"
    if not log.exists():
        return []
    calls: list[list[str]] = []
    cur: list[str] = []
    for line in log.read_text().splitlines():
        if line == "@@":
            calls.append(cur)
            cur = []
        else:
            cur.append(line)
    return calls


def remote_heads(repo: Path) -> str:
    return git(repo.parent / "origin.git", "for-each-ref", "--format=%(refname)", "refs/heads")


def commit(repo: Path, name: str) -> None:
    (repo / name).write_text(name)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", name)


# --- branch -----------------------------------------------------------------------------

def test_branch_creates_without_switching(repo: Path) -> None:
    r = run(repo, "branch", "feat/x", "main")
    assert r.returncode == 0, r.stderr
    assert git(repo, "branch", "--show-current") == "main"
    assert git(repo, "rev-parse", "feat/x") == git(repo, "rev-parse", "main")
    assert git(repo, "config", "--default", "", "branch.feat/x.merge") == ""


def test_branch_switch_creates_and_switches(repo: Path) -> None:
    r = run(repo, "branch", "--switch", "feat/y", "main")
    assert r.returncode == 0, r.stderr
    assert git(repo, "branch", "--show-current") == "feat/y"


@pytest.mark.parametrize(
    "args",
    [
        ("branch", "-D", "main"),  # flag as name
        ("branch", "feat/x"),  # missing base
        ("branch", "feat/x", "main", "extra"),
        ("branch", "bad name", "main"),
        ("branch", "feat..x", "main"),
        ("branch", "main", "main"),  # already exists
        ("branch", "feat/x", "nope"),  # unknown base
        ("branch", "feat/x", "--orphan"),
        ("branch", "--force", "feat/x", "main"),
        ("merge", "main"),
        ("delete", "main"),
        ("push", "--force"),
        ("push", "origin", "main"),
        (),
    ],
)
def test_rejected_arguments(repo: Path, args: tuple[str, ...]) -> None:
    before = git(repo, "for-each-ref")
    r = run(repo, *args)
    assert r.returncode != 0
    assert git(repo, "for-each-ref") == before
    assert git(repo, "branch", "--show-current") == "main"


def test_branch_refuses_dirty_tree(repo: Path) -> None:
    (repo / "untracked.txt").write_text("x")
    r = run(repo, "branch", "feat/x", "main")
    assert r.returncode != 0 and "temiz değil" in r.stderr
    assert git(repo, "branch", "--list", "feat/x") == ""


# --- push -------------------------------------------------------------------------------

def test_push_sends_current_branch_to_same_name(repo: Path) -> None:
    run(repo, "branch", "--switch", "feat/p", "main")
    commit(repo, "a")
    git(repo, "tag", "v9")
    r = run(repo, "push")
    assert r.returncode == 0, r.stderr
    bare = repo.parent / "origin.git"
    assert git(bare, "rev-parse", "refs/heads/feat/p") == git(repo, "rev-parse", "HEAD")
    assert git(bare, "tag") == ""  # no tags pushed


def test_push_rejected_non_fast_forward_stops(repo: Path) -> None:
    commit(repo, "a")
    assert run(repo, "push").returncode == 0
    remote = git(repo.parent / "origin.git", "rev-parse", "main")
    git(repo, "reset", "-q", "--hard", "HEAD~1")  # diverge local main from origin
    commit(repo, "b")
    r = run(repo, "push")  # must be rejected, never forced
    assert r.returncode != 0
    assert git(repo.parent / "origin.git", "rev-parse", "main") == remote


@pytest.mark.parametrize(
    "config",
    [
        [("remote.origin.pushurl", "OTHER")],
        [("remote.origin.pushurl", GH_URL), ("remote.origin.pushurl", "OTHER")],
        [("url.OTHER.pushInsteadOf", GH_URL)],
    ],
)
def test_push_refuses_other_or_multiple_push_targets(
    repo: Path, config: list[tuple[str, str]]
) -> None:
    other = repo.parent / "other.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(other)], check=True)
    for key, value in config:
        git(repo, "config", "--add", key.replace("OTHER", str(other)),
            value.replace("OTHER", str(other)))
    run(repo, "branch", "--switch", "feat/t", "main")
    r = run(repo, "push")
    assert r.returncode != 0 and "gönderim hedefi" in r.stderr
    assert "feat/t" not in remote_heads(repo)
    assert git(other, "for-each-ref") == ""


def test_branch_stops_when_git_status_fails(repo: Path) -> None:
    real = shutil.which("git")
    wrapper = repo.parent / "bin" / "git"
    wrapper.write_text(
        f'#!/bin/sh\n[ "$1" = status ] && exit 128\nexec "{real}" "$@"\n'
    )
    wrapper.chmod(0o755)
    r = run(repo, "branch", "feat/s", "main")
    wrapper.unlink()
    assert r.returncode != 0 and "git status başarısız" in r.stderr
    assert git(repo, "branch", "--list", "feat/s") == ""


def test_push_refuses_detached_head(repo: Path) -> None:
    git(repo, "switch", "-q", "--detach", "HEAD")
    r = run(repo, "push")
    assert r.returncode != 0 and "detached" in r.stderr


def test_push_refuses_upstream_with_other_name(repo: Path) -> None:
    run(repo, "branch", "--switch", "feat/u", "main")
    git(repo, "config", "branch.feat/u.remote", "origin")
    git(repo, "config", "branch.feat/u.merge", "refs/heads/other")
    r = run(repo, "push")
    assert r.returncode != 0 and "belirsiz" in r.stderr
    assert "feat/u" not in remote_heads(repo)


# --- pr ---------------------------------------------------------------------------------

def test_pr_opens_for_pushed_branch(repo: Path) -> None:
    run(repo, "branch", "--switch", "feat/pr", "main")
    commit(repo, "a")
    assert run(repo, "push").returncode == 0
    r = run(repo, "pr", "main", "Add a", "Body with 'quotes'; $(no)")
    assert r.returncode == 0, r.stderr
    assert gh_calls(repo) == [["pr", "create", "--repo", "owner/repo", "--base", "main",
                    "--head", "feat/pr", "--title", "Add a",
                    "--body", "Body with 'quotes'; $(no)"]]


@pytest.mark.parametrize("pushed", [False, True])
def test_pr_refuses_unpushed_branch_without_pushing(repo: Path, pushed: bool) -> None:
    run(repo, "branch", "--switch", "feat/np", "main")
    commit(repo, "a")
    if pushed:
        assert run(repo, "push").returncode == 0
        commit(repo, "b")  # local ahead of origin
    before = remote_heads(repo)
    r = run(repo, "pr", "main", "t", "b")
    assert r.returncode != 0
    assert remote_heads(repo) == before
    assert not (repo.parent / "gh.log").exists()


@pytest.mark.parametrize(
    "args", [("pr", "nope", "t", "b"), ("pr", "main", "", "b"), ("pr", "main", "t"),
             ("pr", "--web", "t", "b")],
)
def test_pr_rejected_arguments(repo: Path, args: tuple[str, ...]) -> None:
    run(repo, "branch", "--switch", "feat/r", "main")
    assert run(repo, "push").returncode == 0
    assert run(repo, *args).returncode != 0
    assert not (repo.parent / "gh.log").exists()


def test_pr_refuses_same_branch_and_non_github(repo: Path) -> None:
    assert run(repo, "pr", "main", "t", "b").returncode != 0
    run(repo, "branch", "--switch", "feat/g", "main")
    assert run(repo, "push").returncode == 0
    git(repo, "config", "remote.origin.url", str(repo.parent / "origin.git"))
    r = run(repo, "pr", "main", "t", "b")
    assert r.returncode != 0 and "GitHub" in r.stderr


# --- issue / label -----------------------------------------------------------------------

def test_issue_create_passes_label_title_body(repo: Path) -> None:
    r = run(repo, "issue", "create", "should-fix", "M7-X: test eksik", "Gövde 'q'; $(no)")
    assert r.returncode == 0, r.stderr
    assert gh_calls(repo) == [["issue", "create", "--repo", "github.com/owner/repo",
                               "--label", "should-fix", "--title", "M7-X: test eksik",
                               "--body", "Gövde 'q'; $(no)"]]


TARGET = "github.com/owner/repo"
VIEW_12 = ["issue", "view", "12", "--repo", TARGET, "--json", "url", "--jq", ".url"]


def test_issue_list_comment_close(repo: Path) -> None:
    assert run(repo, "issue", "list").returncode == 0
    assert run(repo, "issue", "list", "follow-up").returncode == 0
    assert run(repo, "issue", "comment", "12", "not").returncode == 0
    assert run(repo, "issue", "close", "12").returncode == 0
    assert run(repo, "issue", "close", "12", "düzeltildi").returncode == 0
    assert gh_calls(repo) == [
        ["issue", "list", "--repo", TARGET, "--state", "open", "--limit", "200"],
        ["issue", "list", "--repo", TARGET, "--state", "open", "--limit", "200",
         "--label", "follow-up"],
        VIEW_12,
        ["issue", "comment", "12", "--repo", TARGET, "--body", "not"],
        VIEW_12,
        ["issue", "close", "12", "--repo", TARGET],
        VIEW_12,
        ["issue", "close", "12", "--repo", TARGET, "--comment", "düzeltildi"],
    ]


def test_issue_verification_ignores_repo_case(repo: Path) -> None:
    (repo.parent / "view.txt").write_text("https://github.com/OWNER/Repo/issues/12\n")
    r = run(repo, "issue", "comment", "12", "not")
    assert r.returncode == 0, r.stderr
    assert gh_calls(repo)[-1] == ["issue", "comment", "12", "--repo", TARGET, "--body", "not"]


WRITE_ARGS = [("comment", "12", "not"), ("close", "12"), ("close", "12", "c")]


@pytest.mark.parametrize("write", WRITE_ARGS)
@pytest.mark.parametrize(
    "view",
    [
        "https://github.com/owner/repo/pull/12\n",  # number belongs to a PR
        "",
        "https://github.com/other/repo/issues/12\n",
        "https://github.com/owner/repo/issues/13\n",
        "https://ghe.example.invalid/owner/repo/issues/12\n",
        "https://github.com/owner/repo/issues/12/x\n",
        "https://github.com/owner/repo/issues/12\nhttps://github.com/owner/repo/issues/12\n",
    ],
)
def test_issue_write_refuses_unverified_target(
    repo: Path, write: tuple[str, ...], view: str
) -> None:
    (repo.parent / "view.txt").write_text(view)
    r = run(repo, "issue", *write)
    assert r.returncode != 0
    assert gh_calls(repo) == [VIEW_12]


@pytest.mark.parametrize("write", WRITE_ARGS)
def test_issue_write_refuses_when_view_fails(repo: Path, write: tuple[str, ...]) -> None:
    (repo.parent / "view_fail").write_text("")
    r = run(repo, "issue", *write)
    assert r.returncode != 0
    assert gh_calls(repo) == [VIEW_12]


@pytest.mark.parametrize(
    "args",
    [
        ("issue",),
        ("issue", "create", "bug", "t", "b"),  # label not allowed
        ("issue", "create", "should-fix", "", "b"),
        ("issue", "create", "should-fix", "t", " "),
        ("issue", "create", "should-fix", "t"),
        ("issue", "create", "should-fix", "t", "b", "--web"),
        ("issue", "list", "bug"),
        ("issue", "list", "follow-up", "extra"),
        ("issue", "comment", "0", "b"),
        ("issue", "comment", "-1", "b"),
        ("issue", "comment", "12abc", "b"),
        ("issue", "comment", "12", ""),
        ("issue", "close", "--all"),
        ("issue", "close", "12", ""),
        ("issue", "close", "12", "c", "extra"),
        ("issue", "delete", "12"),
        ("issue", "edit", "12", "t"),
        ("issue", "transfer", "12", "o/r"),
        ("issue", "reopen", "12"),
        ("label", "create", "bug"),
        ("label", "delete", "should-fix"),
        ("label",),
        ("label", "ensure", "extra"),
    ],
)
def test_issue_label_rejected_arguments(repo: Path, args: tuple[str, ...]) -> None:
    assert run(repo, *args).returncode != 0
    assert gh_calls(repo) == []


def test_issue_refuses_non_github_origin(repo: Path) -> None:
    git(repo, "config", "remote.origin.url", str(repo.parent / "origin.git"))
    r = run(repo, "issue", "create", "follow-up", "t", "b")
    assert r.returncode != 0 and "GitHub" in r.stderr
    assert gh_calls(repo) == []


def test_label_ensure_creates_only_missing(repo: Path) -> None:
    (repo.parent / "labels.txt").write_text("bug\nshould-fix\n")
    r = run(repo, "label", "ensure")
    assert r.returncode == 0, r.stderr
    assert gh_calls(repo) == [
        ["label", "list", "--repo", TARGET, "--limit", "500", "--json", "name",
         "--jq", ".[].name"],
        ["label", "create", "follow-up", "--repo", TARGET, "--color", "0e8a16",
         "--description", "Verification gap or follow-up"],
    ]


def test_label_ensure_is_noop_when_present(repo: Path) -> None:
    (repo.parent / "labels.txt").write_text("should-fix\nfollow-up\n")
    assert run(repo, "label", "ensure").returncode == 0
    assert [c[:4] for c in gh_calls(repo)] == [["label", "list", "--repo", TARGET]]


# --- lead permissions ---------------------------------------------------------------------

def lead_bash_rules() -> list[tuple[str, str]]:
    text = LEAD.read_text().split("---")[1]
    block = text.split("  bash:\n", 1)[1]
    rules = []
    for line in block.splitlines():
        m = re.match(r'^    "(.+)": (allow|ask|deny)$', line)
        if not m:
            break
        rules.append((m.group(1), m.group(2)))
    return rules


def decide(command: str) -> str:
    # OpenCode: '*' matches any characters; the last matching rule wins.
    result = "ask"
    for pattern, action in lead_bash_rules():
        if re.fullmatch(".*".join(map(re.escape, pattern.split("*"))), command, re.S):
            result = action
    return result


@pytest.mark.parametrize(
    "command",
    ["bash scripts/lead-git.sh push", "bash scripts/lead-git.sh branch feat/x main",
     "bash scripts/lead-git.sh branch --switch feat/x main",
     "bash scripts/lead-git.sh pr main 'Title' 'Body'",
     "bash scripts/lead-git.sh issue create should-fix 'T' 'B'",
     "bash scripts/lead-git.sh issue list", "bash scripts/lead-git.sh issue list follow-up",
     "bash scripts/lead-git.sh issue comment 3 'B'",
     "bash scripts/lead-git.sh issue close 3 'C'",
     "bash scripts/lead-git.sh label ensure", "bash scripts/vite-preview.sh"],
)
def test_lead_allows_interface(command: str) -> None:
    assert decide(command) == "allow"


@pytest.mark.parametrize(
    "command",
    ["git push", "git push origin main", "git push --force origin main",
     "git push origin reconcile/conversion", "gh pr create --base main",
     "gh pr merge 1", "git branch -D main", "git branch feat/x", "git switch -c feat/x",
     "git merge main", "git rebase main", "bash scripts/lead-git.sh push --force",
     "bash scripts/lead-git.sh merge main", "bash scripts/lead-git.sh",
     "gh issue create --title t", "gh issue delete 3", "gh issue close 3",
     "gh label create x", "gh label delete should-fix", "gh api repos/o/r/issues",
     "bash scripts/lead-git.sh label delete should-fix",
     "bash scripts/vite-preview.sh x", "uvicorn app.main:app"],
)
def test_lead_denies_direct_writes(command: str) -> None:
    assert decide(command) == "deny"
