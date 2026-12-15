"""Turn whatever the user pasted into (owner, repo)."""

import re

_NAME = r"[A-Za-z0-9_.-]+"

_PATTERNS = [
    # https://github.com/owner/repo(.git)(/anything)  — also http:// and www.
    re.compile(rf"^(?:https?://)?(?:www\.)?github\.com/({_NAME})/({_NAME}?)(?:\.git)?(?:[/?#].*)?$"),
    # git@github.com:owner/repo.git
    re.compile(rf"^git@github\.com:({_NAME})/({_NAME}?)(?:\.git)?$"),
    # owner/repo
    re.compile(rf"^({_NAME})/({_NAME}?)(?:\.git)?$"),
]


class InvalidRepoUrl(ValueError):
    pass


def parse_repo_url(raw: str) -> tuple[str, str]:
    """Return (owner, repo). Raises InvalidRepoUrl for anything else.

    >>> parse_repo_url("https://github.com/vercel/next.js")
    ('vercel', 'next.js')
    >>> parse_repo_url("github.com/rishitamimmithi/TOC.git")
    ('rishitamimmithi', 'TOC')
    """
    text = (raw or "").strip()
    for pattern in _PATTERNS:
        m = pattern.match(text)
        if m:
            owner, repo = m.group(1), m.group(2)
            if owner in {".", ".."} or repo in {"", ".", ".."}:
                break
            return owner, repo
    raise InvalidRepoUrl(
        "Expected a public GitHub repository, e.g. https://github.com/owner/repo"
    )
