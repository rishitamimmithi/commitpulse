"""Build the training datasets.

    python ml/build_dataset.py                    # all repos in ml/repos.txt
    python ml/build_dataset.py --repos pallets/click psf/requests --max-commits 3000

Outputs (in data/datasets/):
  risk_dataset.csv.gz      one row per commit: features + `bug_inducing` label
  messages_dataset.csv.gz  one row per commit message with its Conventional Commit type (if any)

Labels come from SZZ (Śliwerski, Zimmermann & Zeller, 2005):
  1. find bug-FIX commits (message mentions fix/bug/revert/...)
  2. take the lines each fix deleted or changed
  3. `git blame` those lines just before the fix
  4. the commits that last touched them are labelled bug-INDUCING
SZZ is noisy (false fixes, refactorings, cosmetic changes) — that's a known
limitation you should mention in your write-up.
"""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

import pandas as pd

from app import ingest
from app.commit_types import conventional_type
from app.features import CODE_EXTS, RISK_FEATURES, compute_features
from common import DATASET_DIR, ROOT, read_repo_list

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
CENSOR_DAYS = 180       # newest commits: bugs not found yet → label unreliable
MAX_FIXES_PER_REPO = 1500
MAX_HUNKS_PER_FIX = 30  # huge "fix" commits are usually not real bug fixes


def is_code(path: str) -> bool:
    return "." in path and path.rsplit(".", 1)[-1].lower() in CODE_EXTS


def deleted_ranges(repo: Path, sha: str) -> dict[str, list[tuple[int, int]]]:
    """Line ranges (in the parent version) that the commit deleted/changed, per code file."""
    diff = ingest._git(["show", "--format=", "-U0", "--no-renames", sha], cwd=repo)
    ranges: dict[str, list[tuple[int, int]]] = {}
    current: str | None = None
    for line in diff.splitlines():
        if line.startswith("--- "):
            p = line[4:]
            current = p[2:] if p.startswith("a/") else None
            if current and not is_code(current):
                current = None
        elif current and (m := HUNK.match(line)):
            start, count = int(m.group(1)), int(m.group(2) or 1)
            if count > 0:
                ranges.setdefault(current, []).append((start, start + count - 1))
    return ranges


def blame_origins(repo: Path, fix_sha: str, ranges: dict[str, list[tuple[int, int]]]) -> set[str]:
    origins: set[str] = set()
    hunks = [(p, r) for p, rs in ranges.items() for r in rs][:MAX_HUNKS_PER_FIX]
    for path, (a, b) in hunks:
        try:
            out = ingest._git(
                ["blame", "--porcelain", "-w", "-L", f"{a},{b}", f"{fix_sha}^", "--", path],
                cwd=repo, timeout=60,
            )
        except ingest.GitError:
            continue
        for line in out.splitlines():
            parts = line.split(" ")
            if len(parts) >= 3 and len(parts[0]) == 40 and all(c in "0123456789abcdef" for c in parts[0]):
                origins.add(parts[0])
    return origins


def process_repo(slug: str, max_commits: int | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    owner, name = slug.split("/")
    t0 = time.time()
    path = ingest.clone_or_update(owner, name)
    raw = ingest.read_commits(path, max_commits=max_commits)
    feats = compute_features(raw)
    print(f"  {slug}: {len(feats)} commits read in {time.time() - t0:.0f}s")

    in_window = {f.sha for f in feats}
    fixes = [f for f in feats if f.is_fix and not f.is_merge and not f.is_bot][-MAX_FIXES_PER_REPO:]
    inducing: set[str] = set()
    for i, f in enumerate(fixes, 1):
        rngs = deleted_ranges(path, f.sha)
        if rngs:
            inducing |= blame_origins(path, f.sha, rngs) & in_window
        if i % 100 == 0:
            print(f"    SZZ {i}/{len(fixes)} fixes, {len(inducing)} bug-inducing so far")

    last_ts = max(f.timestamp for f in feats)
    rows, msgs = [], []
    for f in feats:
        row = {"repo": slug, "sha": f.sha, "timestamp": f.timestamp, "author_id": f.author_id,
               "is_merge": f.is_merge, "is_bot": f.is_bot}
        row.update({k: getattr(f, k) for k in RISK_FEATURES})
        row["bug_inducing"] = int(f.sha in inducing)
        row["censored"] = int(last_ts - f.timestamp < CENSOR_DAYS * 86400)
        rows.append(row)
        if not f.is_merge and not f.is_bot:
            msgs.append({"repo": slug, "sha": f.sha, "timestamp": f.timestamp, "message": f.message,
                         "conventional_type": conventional_type(f.message)})
    df = pd.DataFrame(rows)
    rate = df.loc[df.censored == 0, "bug_inducing"].mean()
    print(f"  {slug}: {len(fixes)} fixes → {len(inducing)} bug-inducing, "
          f"positive rate {rate:.1%} (uncensored), {time.time() - t0:.0f}s total")
    return df, pd.DataFrame(msgs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos", nargs="*", help="owner/repo list (default: ml/repos.txt)")
    ap.add_argument("--max-commits", type=int, default=5000, help="newest N commits per repo")
    args = ap.parse_args()

    repos = args.repos or read_repo_list(ROOT / "ml" / "repos.txt")
    risk_parts, msg_parts = [], []
    for slug in repos:
        print(f"→ {slug}")
        try:
            r, m = process_repo(slug, args.max_commits)
        except Exception as e:  # keep going if one repo fails
            print(f"  ! skipped {slug}: {e}")
            continue
        risk_parts.append(r)
        msg_parts.append(m)

    if not risk_parts:
        raise SystemExit("No repositories processed.")
    risk_df = pd.concat(risk_parts, ignore_index=True)
    msg_df = pd.concat(msg_parts, ignore_index=True)
    risk_df.to_csv(DATASET_DIR / "risk_dataset.csv.gz", index=False)
    msg_df.to_csv(DATASET_DIR / "messages_dataset.csv.gz", index=False)
    print(f"\nSaved {len(risk_df)} commits and {len(msg_df)} messages to {DATASET_DIR}")
    print(f"Conventional-commit labelled messages: {msg_df.conventional_type.notna().sum()}")


if __name__ == "__main__":
    main()
