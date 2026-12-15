"""Clone a repo once (bare, cached on disk) and read its history with `git log`.

One `git log --numstat` call gives every commit with per-file line counts and
the author's *original* timezone offset — far faster than one GitHub API call
per commit, and no rate limits.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import config

_REC = "\x1e"  # record separator between commits
_FLD = "\x1f"  # field separator inside the header line
_FORMAT = _REC + _FLD.join(["%H", "%P", "%an", "%ae", "%aI", "%s"])


class GitError(RuntimeError):
    pass


@dataclass
class FileChange:
    path: str
    additions: int
    deletions: int
    binary: bool = False


@dataclass
class RawCommit:
    sha: str
    parents: list[str]
    author_name: str
    author_email: str
    date: datetime  # timezone-aware, in the author's own offset
    subject: str
    files: list[FileChange] = field(default_factory=list)

    @property
    def is_merge(self) -> bool:
        return len(self.parents) > 1


def _git(args: list[str], cwd: Path | None = None, timeout: int = 120) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # fail fast on private repos
    try:
        out = subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired as e:
        raise GitError("git timed out — the repository may be too large") from e
    except subprocess.CalledProcessError as e:
        msg = (e.stderr or "").strip().splitlines()
        raise GitError(msg[-1] if msg else "git command failed") from e
    return out.stdout


def repo_path(owner: str, repo: str) -> Path:
    return config.REPO_CACHE_DIR / f"{owner}__{repo}.git"


def clone_or_update(owner: str, repo: str) -> Path:
    """Bare-clone the repo, or fetch new commits if we already have it."""
    path = repo_path(owner, repo)
    url = f"https://github.com/{owner}/{repo}.git"
    if path.exists():
        _git(["fetch", "--quiet", "--prune", url, "+HEAD:refs/heads/_head"],
             cwd=path, timeout=config.CLONE_TIMEOUT_S)
        _git(["symbolic-ref", "HEAD", "refs/heads/_head"], cwd=path)
    else:
        _git(["clone", "--bare", "--quiet", url, str(path)], timeout=config.CLONE_TIMEOUT_S)
    return path


def head_sha(path: Path) -> str:
    return _git(["rev-parse", "HEAD"], cwd=path).strip()


def count_commits(path: Path) -> int:
    return int(_git(["rev-list", "--count", "HEAD"], cwd=path).strip())


def read_commits(path: Path, max_commits: int | None = None) -> list[RawCommit]:
    """Return commits OLDEST → NEWEST (first-parent history of HEAD)."""
    args = ["log", "--no-renames", "--numstat", f"--format={_FORMAT}", "HEAD"]
    if max_commits:
        args.insert(1, f"-n{int(max_commits)}")
    text = _git(args, cwd=path, timeout=300)
    commits = [c for c in (_parse_block(b) for b in text.split(_REC)) if c]
    commits.reverse()
    return commits


def _parse_block(block: str) -> RawCommit | None:
    lines = block.strip("\n").split("\n")
    if not lines or not lines[0]:
        return None
    parts = lines[0].split(_FLD)
    if len(parts) < 6:
        return None
    sha, parents, name, email, iso_date, subject = parts[:6]
    commit = RawCommit(
        sha=sha,
        parents=parents.split() if parents else [],
        author_name=name,
        author_email=email.lower(),
        date=datetime.fromisoformat(iso_date),
        subject=subject,
    )
    for line in lines[1:]:
        cols = line.split("\t")
        if len(cols) != 3:
            continue
        add, dele, p = cols
        binary = add == "-" or dele == "-"
        commit.files.append(FileChange(
            path=p,
            additions=0 if binary else int(add),
            deletions=0 if binary else int(dele),
            binary=binary,
        ))
    return commit
