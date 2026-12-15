"""Per-commit features.

This module is the SINGLE source of truth for features: the backend uses it to
score commits, and ml/build_dataset.py uses it to build the training set. Never
compute a feature differently in training and serving ("train/serve skew").

Most risk features follow the just-in-time defect prediction literature
(Kamei et al., 2013): size, diffusion, history and experience.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .ingest import RawCommit

# File extensions that count as "code" for the polyglot index
CODE_EXTS = {
    "py", "js", "jsx", "ts", "tsx", "java", "kt", "c", "h", "cc", "cpp", "hpp",
    "cs", "go", "rs", "rb", "php", "swift", "scala", "m", "mm", "r", "jl",
    "sh", "lua", "dart", "vue", "svelte", "sql", "ipynb", "css", "scss", "html",
}

BOT_PATTERN = re.compile(r"\[bot\]|dependabot|renovate|github-actions|pre-commit-ci|greenkeeper", re.I)
FIX_PATTERN = re.compile(
    r"\b(fix(e[sd])?|bug(s|fix)?|hotfix|patch(ed)?|revert(s|ed)?|crash|broken|regression|"
    r"resolve[sd]?\s+#\d+|close[sd]?\s+#\d+)\b",
    re.I,
)
NOREPLY = re.compile(r"^(?:\d+\+)?([^@]+)@users\.noreply\.github\.com$")

# Feature columns the risk model is trained on (order matters).
RISK_FEATURES = [
    "la", "ld", "lt_log", "nf", "nd", "ns", "entropy",
    "ndev", "age_days", "nuc",
    "exp", "rexp", "sexp",
    "is_fix", "offhours", "weekend", "msg_len",
]


def is_bot(name: str, email: str) -> bool:
    return bool(BOT_PATTERN.search(name) or BOT_PATTERN.search(email))


def is_fix_message(message: str) -> bool:
    return bool(FIX_PATTERN.search(message))


class IdentityResolver:
    """Map (name, email) pairs to one stable author id.

    GitHub "noreply" emails reveal the login; otherwise the email is the id, and a
    name already seen with a different email is merged into the first id.
    """

    def __init__(self) -> None:
        self._by_email: dict[str, str] = {}
        self._by_name: dict[str, str] = {}
        self.display_name: dict[str, str] = {}

    def resolve(self, name: str, email: str) -> str:
        email = email.lower().strip()
        key_name = name.strip().lower()
        if email in self._by_email:
            return self._by_email[email]
        m = NOREPLY.match(email)
        author_id = m.group(1).lower() if m else (self._by_name.get(key_name) or email or key_name)
        self._by_email[email] = author_id
        self._by_name.setdefault(key_name, author_id)
        self.display_name.setdefault(author_id, name.strip() or author_id)
        return author_id


@dataclass
class CommitFeatures:
    sha: str
    author_id: str
    author_name: str
    timestamp: float              # unix seconds (UTC)
    hour_local: int               # author's own local hour, 0-23
    tz_offset_minutes: int
    weekday: int                  # 0 = Monday
    message: str
    is_merge: bool
    is_bot: bool
    files: list[str] = field(default_factory=list)
    # size
    la: int = 0                   # lines added
    ld: int = 0                   # lines deleted
    lt_log: float = 0.0           # log(1 + avg prior size of touched files, in lines)
    # diffusion
    nf: int = 0                   # files touched
    nd: int = 0                   # directories touched
    ns: int = 0                   # top-level subsystems touched
    entropy: float = 0.0          # how evenly the change is spread over files (0-1)
    # history
    ndev: int = 0                 # distinct earlier authors of the touched files
    age_days: float = 0.0         # mean days since touched files were last changed
    nuc: int = 0                  # earlier commits that touched these files
    # experience
    exp: int = 0                  # author's earlier commits
    rexp: float = 0.0             # recent experience, weighted by years ago
    sexp: int = 0                 # author's earlier commits in these subsystems
    # misc
    is_fix: int = 0
    offhours: int = 0             # 00:00-05:59 in the author's local time
    weekend: int = 0
    msg_len: int = 0
    interval_hours: float | None = None  # time since the previous commit
    polyglot_index: int = 1

    @property
    def churn(self) -> int:
        return self.la + self.ld

    def risk_vector(self) -> list[float]:
        return [float(getattr(self, name)) for name in RISK_FEATURES]


def _subsystem(path: str) -> str:
    parts = PurePosixPath(path).parts
    return parts[0] if len(parts) > 1 else "(root)"


def _directory(path: str) -> str:
    return str(PurePosixPath(path).parent)


def compute_features(commits: list[RawCommit]) -> list[CommitFeatures]:
    """Compute features for commits given OLDEST → NEWEST.

    History features only look at commits *before* the current one, so there is
    no leakage from the future.
    """
    ids = IdentityResolver()
    file_last_change: dict[str, float] = {}
    file_authors: dict[str, set[str]] = defaultdict(set)
    file_changes: dict[str, int] = defaultdict(int)
    file_size: dict[str, int] = defaultdict(int)  # approx. current lines per file
    author_times: dict[str, list[float]] = defaultdict(list)
    author_subsys: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    out: list[CommitFeatures] = []
    prev_ts: float | None = None

    for c in commits:
        author = ids.resolve(c.author_name, c.author_email)
        ts = c.date.timestamp()
        offset = c.date.utcoffset()
        files = [f for f in c.files if not f.binary]
        paths = [f.path for f in c.files]

        f = CommitFeatures(
            sha=c.sha,
            author_id=author,
            author_name=ids.display_name[author],
            timestamp=ts,
            hour_local=c.date.hour,
            tz_offset_minutes=int(offset.total_seconds() // 60) if offset else 0,
            weekday=c.date.weekday(),
            message=c.subject,
            is_merge=c.is_merge,
            is_bot=is_bot(c.author_name, c.author_email),
            files=paths,
        )

        # size
        f.la = sum(x.additions for x in files)
        f.ld = sum(x.deletions for x in files)
        if paths:
            f.lt_log = math.log1p(sum(file_size[p] for p in paths) / len(paths))

        # diffusion
        f.nf = len(paths)
        f.nd = len({_directory(p) for p in paths})
        subsystems = {_subsystem(p) for p in paths}
        f.ns = len(subsystems)
        changed = [x.additions + x.deletions for x in files]
        total = sum(changed)
        if total > 0 and len(changed) > 1:
            probs = [x / total for x in changed if x > 0]
            h = -sum(p * math.log2(p) for p in probs)
            f.entropy = h / math.log2(len(changed))

        # history (before this commit)
        prior_devs: set[str] = set()
        ages: list[float] = []
        for p in paths:
            prior_devs |= file_authors[p]
            f.nuc += file_changes[p]
            if p in file_last_change:
                # author dates can go backwards after rebases → clip at 0
                ages.append(max(0.0, ts - file_last_change[p]) / 86400)
        f.ndev = len(prior_devs)
        f.age_days = sum(ages) / len(ages) if ages else 0.0

        # experience (before this commit)
        past = author_times[author]
        f.exp = len(past)
        f.rexp = sum(1.0 / (1.0 + max(0.0, (ts - t) / (365 * 86400))) for t in past)
        f.sexp = sum(author_subsys[author][s] for s in subsystems)

        # misc
        f.is_fix = int(is_fix_message(c.subject))
        f.offhours = int(0 <= c.date.hour <= 5)
        f.weekend = int(c.date.weekday() >= 5)
        f.msg_len = len(c.subject)
        f.interval_hours = None if prev_ts is None else max(0.0, (ts - prev_ts) / 3600)
        exts = {p.rsplit(".", 1)[-1].lower() for p in paths if "." in p}
        f.polyglot_index = max(1, len(exts & CODE_EXTS))

        out.append(f)

        # update running state AFTER computing features
        prev_ts = ts
        author_times[author].append(ts)
        for s in subsystems:
            author_subsys[author][s] += 1
        for x in c.files:
            file_last_change[x.path] = ts
            file_authors[x.path].add(author)
            file_changes[x.path] += 1
            file_size[x.path] = max(0, file_size[x.path] + x.additions - x.deletions)

    return out
