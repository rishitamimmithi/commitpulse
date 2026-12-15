import pytest

from app.github_url import InvalidRepoUrl, parse_repo_url


@pytest.mark.parametrize("raw, expected", [
    ("https://github.com/pallets/click", ("pallets", "click")),
    ("https://github.com/pallets/click.git", ("pallets", "click")),
    ("https://github.com/pallets/click/", ("pallets", "click")),
    ("https://github.com/pallets/click/tree/main/src", ("pallets", "click")),
    ("github.com/rishitamimmithi/TOC.git", ("rishitamimmithi", "TOC")),
    ("http://www.github.com/vercel/next.js", ("vercel", "next.js")),
    ("git@github.com:psf/requests.git", ("psf", "requests")),
    ("psf/requests", ("psf", "requests")),
    ("  psf/requests  ", ("psf", "requests")),
])
def test_valid(raw, expected):
    assert parse_repo_url(raw) == expected


@pytest.mark.parametrize("raw", [
    "", "https://gitlab.com/a/b", "https://github.com/onlyowner", "a/b/c d",
    "https://github.com/../etc", "a;rm -rf/b",
])
def test_invalid(raw):
    with pytest.raises(InvalidRepoUrl):
        parse_repo_url(raw)
