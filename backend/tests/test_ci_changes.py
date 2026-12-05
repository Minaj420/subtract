"""CI job selector: docs-only skips, full/none vs subset selection, fallbacks, renames."""

import importlib.util
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / ".github" / "scripts" / "ci_changes.py"
spec = importlib.util.spec_from_file_location("ci_changes", SCRIPT)
assert spec is not None and spec.loader is not None
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)

A, B, C, Z = "a" * 40, "b" * 40, "c" * 40, "0" * 40
ALL = {"backend", "frontend", "docker"}
DOCS = ["docs/a.md"]


class FakeGit:
    """Returns `paths` only for the expected diff revisions; records every call."""

    def __init__(self, paths: list[str] | None, revisions: list[str], fail: set[str] | None = None):
        self.paths, self.revisions, self.fail = paths, revisions, fail or set()
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> bytes | None:
        self.calls.append(args)
        if args[0] in self.fail:
            return None
        if args[0] == "diff":
            revs = args[args.index("-z") + 1 : args.index("--")]
            if self.paths is None or revs != self.revisions:
                return None
            return b"\0".join(p.encode() for p in self.paths) + b"\0"
        if args[0] == "rev-parse":
            assert args[-1] == "refs/remotes/origin/main^{commit}"
            return (C + "\n").encode()
        if args[0] == "merge-base":
            assert args[1:] == [C, B]
            return (A + "\n").encode()
        raise AssertionError(args)

    def diffs(self) -> list[list[str]]:
        return [c for c in self.calls if c[0] == "diff"]


def push(ref: str, before: Any = A, after: Any = B, default: Any = "main") -> dict[str, Any]:
    event: dict[str, Any] = {"ref": ref, "after": after}
    if before is not None:
        event["before"] = before
    if default is not None:
        event["repository"] = {"default_branch": default}
    return event


PR = {"pull_request": {"base": {"sha": A}, "head": {"sha": B}}}
PUSH_REVS = [A, B]
PR_REVS = [f"{A}...{B}"]


def run_push(ref: str, paths: list[str] | None, event: Any = None, revs: Any = None) -> Any:
    git = FakeGit(paths, revs or PUSH_REVS)
    return ci.select_jobs("push", ref, event or push(ref), git), git


def run_pr(paths: list[str] | None) -> Any:
    git = FakeGit(paths, PR_REVS)
    return ci.select_jobs("pull_request", "refs/pull/1/merge", PR, git), git


@pytest.mark.parametrize(
    "paths", [["STATE.md"], ["README.md", "AGENTS.md"], DOCS + ["docs/a/b.md"]]
)
def test_docs_only_starts_nothing_on_main_pr_and_branch(paths: list[str]) -> None:
    assert run_push("refs/heads/main", paths)[0] == set()
    trunk = push("refs/heads/trunk", default="trunk")
    assert run_push("refs/heads/trunk", paths, trunk)[0] == set()
    assert run_pr(paths)[0] == set()
    assert run_push("refs/heads/work", paths)[0] == set()


@pytest.mark.parametrize("path", ["backend/tests/test_x.py", "backend/app/a.py", "frontend/a.ts"])
def test_main_push_and_pr_with_code_run_all_jobs(path: str) -> None:
    result, git = run_push("refs/heads/main", [path])
    assert result == ALL and git.diffs()  # a real SHA diff happened, no early return
    result, git = run_pr([path])
    assert result == ALL and git.diffs()
    assert run_pr(DOCS + [path])[0] == ALL


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("backend/tests/test_x.py", {"backend"}),
        ("backend/app/main.py", {"backend", "docker"}),
        ("backend/pyproject.toml", {"backend", "docker"}),
        ("frontend/src/App.tsx", {"frontend", "docker"}),
        ("frontend/README.md", {"frontend", "docker"}),
        ("Dockerfile", {"backend", "docker"}),
        ("compose.yml", {"backend", "docker"}),
        (".dockerignore", {"backend", "docker"}),
        (".github/workflows/ci.yml", ALL),
        (".github/scripts/ci_changes.py", ALL),
        ("scripts/unknown.sh", ALL),
        ("docs/diagram.png", ALL),
        ("notes.txt", ALL),
    ],
)
def test_work_branch_selects_affected_subset(path: str, expected: set[str]) -> None:
    assert run_push("refs/heads/work", [path])[0] == expected


def test_work_branch_mixed_diff_unions_and_docs_do_not_hide_code() -> None:
    paths = DOCS + ["backend/tests/test_x.py", "frontend/src/a.ts"]
    assert run_push("refs/heads/w", paths)[0] == ALL
    assert run_push("refs/heads/w", DOCS + ["backend/tests/t.py"])[0] == {"backend"}


def test_tag_and_unclear_events_run_everything() -> None:
    assert run_push("refs/tags/v1", DOCS)[0] == ALL
    git = FakeGit(DOCS, PUSH_REVS)
    assert ci.select_jobs("workflow_dispatch", "refs/heads/w", {}, git) == ALL
    assert ci.select_jobs("push", "refs/heads/w", None, git) == ALL


@pytest.mark.parametrize(
    "event",
    [
        push("refs/heads/w", before=None),
        push("refs/heads/w", before=""),
        push("refs/heads/w", before="0" * 39),
        push("refs/heads/w", before="0" * 41),
        push("refs/heads/w", before="--output=x"),
        push("refs/heads/w", before=7),
        push("refs/heads/w", after="nope"),
    ],
)
def test_missing_or_invalid_before_after_runs_everything(event: Any) -> None:
    result, git = run_push("refs/heads/w", DOCS, event)
    assert result == ALL and not git.diffs()


@pytest.mark.parametrize("paths", [None, []])
def test_missing_or_empty_diff_runs_everything(paths: list[str] | None) -> None:
    assert run_push("refs/heads/w", paths)[0] == ALL
    assert run_push("refs/heads/main", paths)[0] == ALL
    assert run_pr(paths)[0] == ALL


def test_wrong_diff_revisions_are_not_trusted() -> None:
    git = FakeGit(DOCS, ["x", "y"])  # fake only answers for other revisions -> unknown
    assert ci.select_jobs("push", "refs/heads/w", push("refs/heads/w"), git) == ALL
    assert git.diffs()[0][git.diffs()[0].index("-z") + 1 : -1] == PUSH_REVS


def test_pr_with_bad_event_data_runs_everything() -> None:
    git = FakeGit(DOCS, PR_REVS)
    assert ci.select_jobs("pull_request", "r", {}, git) == ALL
    bad = {"pull_request": {"base": {"sha": "--output=x"}, "head": {"sha": B}}}
    assert ci.select_jobs("pull_request", "r", bad, git) == ALL
    assert not git.diffs()


def test_new_branch_uses_merge_base_with_known_default_branch() -> None:
    event = push("refs/heads/w", before=Z)
    result, git = run_push("refs/heads/w", DOCS, event, revs=[A, B])
    assert result == set()
    assert [c[c.index("-z") + 1 : -1] for c in git.diffs()] == [[A, B]]
    code, _ = run_push("refs/heads/w", ["backend/tests/t.py"], event, revs=[A, B])
    assert code == {"backend"}


def test_new_branch_without_default_metadata_or_refs_runs_everything() -> None:
    no_meta = push("refs/heads/w", before=Z, default=None)
    result, git = run_push("refs/heads/w", DOCS, no_meta, revs=[A, B])
    assert result == ALL and not git.calls
    event = push("refs/heads/w", before=Z)
    for failing in ("rev-parse", "merge-base"):
        git = FakeGit(DOCS, [A, B], {failing})
        assert ci.select_jobs("push", "refs/heads/w", event, git) == ALL
    assert run_push("refs/heads/main", DOCS, push("refs/heads/main", before=Z))[0] == ALL


def test_git_is_called_without_shell(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> Any:
        seen.update(cmd=cmd, **kwargs)
        return subprocess.CompletedProcess(cmd, 0, b"x", b"")

    monkeypatch.setattr(ci.subprocess, "run", fake_run)
    assert ci.run_git(["status"]) == b"x"
    assert seen["cmd"] == ["git", "status"] and seen["shell"] is False


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_real_git_rename_and_deletion_report_both_sides(tmp_path: Path) -> None:
    def git(args: list[str]) -> bytes | None:
        done = subprocess.run(["git", "-C", str(tmp_path), *args], capture_output=True, check=False)
        return done.stdout if done.returncode == 0 else None

    def g(*args: str) -> str:
        out = git(["-c", "user.name=t", "-c", "user.email=t@t", *args])
        assert out is not None
        return out.decode().strip()

    g("init", "-q")
    g("config", "commit.gpgsign", "false")
    g("config", "tag.gpgsign", "false")
    (tmp_path / "docs").mkdir()
    (tmp_path / "backend").mkdir()
    (tmp_path / "docs" / "a.md").write_text("a\n")
    (tmp_path / "backend" / "gone.py").write_text("x = 1\n")
    g("add", ".")
    g("commit", "-q", "-m", "one")
    before = g("rev-parse", "HEAD")
    g("mv", "docs/a.md", "backend/a.md")  # docs file moved into code
    g("rm", "-q", "backend/gone.py")
    g("commit", "-q", "-m", "two")
    after = g("rev-parse", "HEAD")

    paths = ci.diff_paths(git, [before, after])
    assert sorted(paths) == ["backend/a.md", "backend/gone.py", "docs/a.md"]
    event = push("refs/heads/w", before=before, after=after)
    assert ci.select_jobs("push", "refs/heads/w", event, git) == {"backend", "docker"}
    main = push("refs/heads/main", before=before, after=after)
    assert ci.select_jobs("push", "refs/heads/main", main, git) == ALL
