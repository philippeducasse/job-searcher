"""Turn a careers URL into (ats, slug).

1. Match well-known ATS URL patterns directly.
2. Otherwise fetch the page and look for ATS links/embeds in the HTML.
3. Otherwise, if the page carries schema.org JobPosting JSON-LD, use the
   generic JSON-LD adapter.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .base import HTML_HEADERS, BoardNotFound, fetch
from .jsonld import extract_postings

_SLUG = r"([A-Za-z0-9][A-Za-z0-9_.-]*)"
_SKIP_SLUGS = {"embed", "api", "v1", "v0", "www", "jobs", "j", "o", "app", "careers", "static", "assets",
               "js", "css", "job_board", "posting-api", "job-board", "companies", "accounts", "postings"}

# Order matters only for readability; every pattern is tried.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("greenhouse", re.compile(r"boards-api\.greenhouse\.io/v1/boards/" + _SLUG, re.I)),
    ("greenhouse", re.compile(r"greenhouse\.io/embed/job_board(?:/js)?\?(?:[^\"'\s]*&)?for=" + _SLUG, re.I)),
    ("greenhouse", re.compile(r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io/" + _SLUG, re.I)),
    ("lever", re.compile(r"jobs\.(?:eu\.)?lever\.co/" + _SLUG, re.I)),
    ("lever", re.compile(r"api\.(?:eu\.)?lever\.co/v0/postings/" + _SLUG, re.I)),
    ("ashby", re.compile(r"api\.ashbyhq\.com/posting-api/job-board/" + _SLUG, re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/" + _SLUG, re.I)),
    ("personio", re.compile(r"(?<![A-Za-z0-9-])([A-Za-z0-9][A-Za-z0-9-]*)\.jobs\.personio\.(?:de|com)", re.I)),
    ("smartrecruiters", re.compile(r"api\.smartrecruiters\.com/v1/companies/" + _SLUG, re.I)),
    ("smartrecruiters", re.compile(r"(?:jobs|careers)\.smartrecruiters\.com/" + _SLUG, re.I)),
    ("recruitee", re.compile(r"(?<![A-Za-z0-9-])([A-Za-z0-9][A-Za-z0-9-]*)\.recruitee\.com", re.I)),
    ("workable", re.compile(r"apply\.workable\.com/(?:api/v\d/accounts/)?" + _SLUG, re.I)),
]


class DetectionError(Exception):
    pass


@dataclass(frozen=True)
class Detected:
    ats: str
    slug: str


def _matches(text: str) -> list[Detected]:
    found = []
    for ats, rx in PATTERNS:
        for m in rx.finditer(text):
            slug = m.group(1).rstrip(".").strip()
            if ats in ("greenhouse", "lever", "ashby", "smartrecruiters", "workable"):
                slug = slug.split("/")[0]
            if slug and slug.lower() not in _SKIP_SLUGS:
                found.append(Detected(ats, slug))
    return found


def detect_from_url(url: str) -> Detected | None:
    matches = _matches(url)
    return matches[0] if matches else None


def detect_from_html(html: str) -> Detected | None:
    matches = _matches(html)
    if not matches:
        return None
    return Counter(matches).most_common(1)[0][0]


def detect(url: str) -> Detected:
    url = url.strip()
    if not re.match(r"https?://", url, re.I):
        url = "https://" + url
    found = detect_from_url(url)
    if found:
        return found
    try:
        resp = fetch(url, headers=HTML_HEADERS)
    except BoardNotFound as exc:
        raise DetectionError(f"Page not found (404): {url}") from exc
    except Exception as exc:  # noqa: BLE001 - surface any fetch problem to the caller
        reason = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        raise DetectionError(f"Could not fetch {url}: {reason}") from exc
    # A redirect may land on the ATS itself.
    found = detect_from_url(str(resp.url)) or detect_from_html(resp.text)
    if found:
        return found
    if extract_postings(resp.text):
        return Detected("jsonld", "")
    raise DetectionError(f"No known ATS or JSON-LD job postings found at {url}")
