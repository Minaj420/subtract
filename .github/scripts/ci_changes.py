"""Select which CI jobs to run from the changed files of a GitHub event.

Standard library only. Git is invoked with an argv list (never a shell) and every
unknown, missing or failing input falls back to running all jobs, so an unknown
state can never become a false negative. Event data is read from the trusted
GITHUB_EVENT_NAME / GITHUB_REF / GITHUB_EVENT_PATH environment, never from
workflow-interpolated text. Results are written to GITHUB_OUTPUT.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable
from typing import Any

JOBS = ("backend", "frontend", "docker")
ALL = frozenset(JOBS)
NONE: frozenset[str] = frozenset()
ZERO_SHA = re.compile(r"0{40}|0{64}")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")

# git(args) -> stdout bytes, or None when the command failed.
Git = Callable[[list[str]], bytes | None]


def is_docs_only(path: str) -> bool:
    """Files known to need no test job: STATE.md, root Markdown, docs/**/*.md."""
    if not path.endswith(".md"):
        return False
    return "/" not in path or path.startswith("docs/")


def classify_path(path: str) -> frozenset[str]:
    if is_docs_only(path):
        return NONE
    if path.startswith("backend/tests/"):
        return frozenset({"backend"})
    if path.startswith("backend/"):
        return frozenset({"backend", "docker"})
    if path.startswith("frontend/"):
        return frozenset({"frontend", "docker"})
    if path in {"Dockerfile", "compose.yml", ".dockerignore"}:
        return frozenset({"backend", "docker"})
    return ALL  # .github/** and every unknown path


def classify(paths: Iterable[str]) -> frozenset[str]:
    selected: set[str] = set()
    for path in paths:
        selected |= classify_path(path)
        if selected == ALL:
            break
    return frozenset(selected)


def run_git(args: list[str]) -> bytes | None:
    try:
        result = subprocess.run(
            ["git", *args], capture_output=True, check=False, shell=False, timeout=60
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def sha_of(value: object) -> str | None:
    """A full lowercase hex object id, or None. Git itself fails on absent objects."""
    return value if isinstance(value, str) and SHA.fullmatch(value) else None


def diff_paths(git: Git, revisions: list[str]) -> list[str] | None:
    """Changed paths (both sides of renames, deletions included); None if unknown."""
    out = git(["diff", "--name-only", "--no-renames", "-z", *revisions, "--"])
    if out is None:
        return None
    paths = [p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p]
    return paths or None  # an empty diff is treated as unknown


def _get(data: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def new_branch_paths(git: Git, default: object, after: str) -> list[str] | None:
    """Diff against the merge-base with the default branch; no guessing of its name."""
    if not isinstance(default, str) or not default:
        return None
    out = git(["rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{default}^{{commit}}"])
    base = sha_of(out.decode().strip()) if out else None
    out = git(["merge-base", base, after]) if base else None
    merge_base = sha_of(out.decode().strip()) if out else None
    return diff_paths(git, [merge_base, after]) if merge_base else None


def changed_paths(event_name: str, event: Any, ref: str, git: Git) -> list[str] | None:
    """Changed paths where a diff is meaningful; None means unknown (run everything)."""
    if event_name == "pull_request":
        base = sha_of(_get(event, "pull_request", "base", "sha"))
        head = sha_of(_get(event, "pull_request", "head", "sha"))
        return diff_paths(git, [f"{base}...{head}"]) if base and head else None

    if event_name != "push" or not ref.startswith("refs/heads/"):
        return None  # tags and any unclear event keep running every job

    after = sha_of(_get(event, "after"))
    before = _get(event, "before")
    if after is None or not isinstance(before, str):
        return None
    if ZERO_SHA.fullmatch(before):
        if is_default_ref(ref, event):
            return None  # nothing to compare a brand-new default branch with
        return new_branch_paths(git, _get(event, "repository", "default_branch"), after)
    before_sha = sha_of(before)
    return diff_paths(git, [before_sha, after]) if before_sha else None


def is_default_ref(ref: str, event: Any) -> bool:
    default = _get(event, "repository", "default_branch")
    return ref == "refs/heads/main" or (isinstance(default, str) and ref == f"refs/heads/{default}")


def select_jobs(event_name: str, ref: str, event: Any, git: Git = run_git) -> frozenset[str]:
    """PRs and main/default pushes run all jobs or none; other branches a subset."""
    try:
        paths = changed_paths(event_name, event, ref, git)
        if paths is None:
            return ALL
        selected = classify(paths)
        if event_name == "pull_request" or is_default_ref(ref, event):
            return ALL if selected else NONE
        return selected
    except Exception:  # any failure must fall back to everything
        return ALL


def main() -> int:
    event: Any = None
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as handle:
            event = json.load(handle)
    except (KeyError, OSError, ValueError):
        pass
    selected = select_jobs(
        os.environ.get("GITHUB_EVENT_NAME", ""), os.environ.get("GITHUB_REF", ""), event
    )
    lines = [f"{job}={'true' if job in selected else 'false'}" for job in JOBS]
    print("\n".join(lines))
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
