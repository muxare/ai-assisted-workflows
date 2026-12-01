"""Churn and co-change from git history. Shell: runs git once per call, never once per file.

Paths are relative to the folder asked about, which may be a subfolder of the repository. When the
folder is not inside a git repository, or git is missing, every reader returns an empty result and
`note` says why.
"""
from __future__ import annotations

import subprocess
from itertools import combinations
from pathlib import Path

MARK = "\x1ecommit"  # git writes %x1e as the record separator byte


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None


def note(repo: Path) -> str:
    """Empty when history can be read; otherwise one line on why it cannot."""
    done = _git(repo, "rev-parse", "--is-inside-work-tree")
    if done is None:
        return "git is not available; churn and co-change are empty"
    if done.returncode != 0 or done.stdout.strip() != "true":
        return f"{repo} is not inside a git work tree; churn and co-change are empty"
    head = _git(repo, "rev-parse", "--verify", "-q", "HEAD")
    if head is None or head.returncode != 0:
        return "the repository has no commits yet; churn and co-change are empty"
    return ""


def commits(repo: Path, since_days: int, problems: list[str] | None = None) -> list[list[str]]:
    """Files touched by each non-merge commit in the window, newest first. One `git log` pass.

    When git fails, the result is empty and the reason is appended to `problems`.
    """
    if note(repo):
        return []
    done = _git(repo, "-c", "core.quotePath=false", "log", "--no-merges", "--no-renames", "--relative", f"--since={int(since_days)}.days.ago",
                "--name-only", "--format=%x1ecommit", "--", ".")
    if done is None or done.returncode != 0:
        if problems is not None:
            reason = done.stderr.strip().splitlines()[-1] if done is not None and done.stderr.strip() else "git did not run"
            problems.append(f"git log failed ({reason}); churn and co-change are empty")
        return []
    out: list[list[str]] = []
    for block in done.stdout.split(MARK):
        files = sorted({line.strip() for line in block.splitlines() if line.strip()})
        if files:
            out.append(files)
    return out


def churn(repo: Path, since_days: int, paths: set[str] | None = None,
          log: list[list[str]] | None = None) -> dict[str, int]:
    """Commits touching each file in the window. `paths` keeps only those files; `log` reuses a `commits` result."""
    log = commits(repo, since_days) if log is None else log
    counts: dict[str, int] = {}
    for files in log:
        for path in files:
            if paths is None or path in paths:
                counts[path] = counts.get(path, 0) + 1
    return dict(sorted(counts.items()))


def co_change(repo: Path, since_days: int, min_shared: int, max_files_per_commit: int,
              paths: set[str] | None = None, log: list[list[str]] | None = None) -> list[dict]:
    """File pairs that change in the same commits.

    Commits touching more than `max_files_per_commit` files (after the `paths` filter) are ignored:
    mass renames and formatting runs couple everything to everything. `degree` is the shared commits
    over the mean of the two files' own commit counts, as in Tornhill's change coupling.
    """
    log = commits(repo, since_days) if log is None else log
    revisions: dict[str, int] = {}
    shared: dict[tuple[str, str], int] = {}
    for files in log:
        kept = [path for path in files if paths is None or path in paths]
        if not kept or len(kept) > max_files_per_commit:
            continue
        for path in kept:
            revisions[path] = revisions.get(path, 0) + 1
        for pair in combinations(kept, 2):
            shared[pair] = shared.get(pair, 0) + 1
    out = []
    for (a, b), count in shared.items():
        if count < min_shared:
            continue
        degree = count / ((revisions[a] + revisions[b]) / 2)
        out.append({"a": a, "b": b, "shared": count, "degree": round(degree, 3)})
    out.sort(key=lambda row: (-row["shared"], -row["degree"], row["a"], row["b"]))
    return out
