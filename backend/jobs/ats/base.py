"""Shared pieces for ATS adapters.

An adapter turns one company's job board into a list of NormalizedJob. It does
no filtering: relevance is decided centrally in jobs.filters.
"""
from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
from django.conf import settings


@dataclass
class NormalizedJob:
    external_id: str
    title: str
    apply_url: str
    locations: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    remote: bool | None = None
    department: str = ""
    posted_at: datetime | None = None

    @property
    def location_display(self) -> str:
        seen, out = set(), []
        for loc in self.locations:
            if loc and loc not in seen:
                seen.add(loc)
                out.append(loc)
        return " · ".join(out)[:500]


# Careers pages (not ATS APIs) often sit behind bot filters that reject unknown agents.
HTML_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/130.0 Safari/537.36 job-searcher/0.1",
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en,de;q=0.8",
}


class BoardNotFound(Exception):
    """The ATS says this company/slug does not exist."""


_client: httpx.Client | None = None


def client() -> httpx.Client:
    global _client
    if _client is None:
        cfg = settings.SCRAPER
        _client = httpx.Client(
            timeout=cfg["TIMEOUT"],
            follow_redirects=True,
            headers={"User-Agent": cfg["USER_AGENT"], "Accept": "application/json, */*"},
            limits=httpx.Limits(max_connections=cfg["MAX_WORKERS"] * 2),
        )
    return _client


def fetch(url: str, *, method: str = "GET", retries: int = 2, **kwargs) -> httpx.Response:
    """HTTP request with small retry/backoff on transient errors. 404 -> BoardNotFound."""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = client().request(method, url, **kwargs)
            if resp.status_code == 404:
                raise BoardNotFound(url)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            resp.raise_for_status()
            return resp
        except (httpx.TransportError,) as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            raise
    raise last_exc or RuntimeError("unreachable")


def parse_dt(value) -> datetime | None:
    """Parse ISO strings or epoch milliseconds into aware datetimes."""
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
        s = str(value).strip().replace("Z", "+00:00")
        if s.endswith(" UTC"):  # Recruitee: "2026-11-27 15:40:24 UTC"
            s = s[:-4] + "+00:00"
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


_TAG = re.compile(r"<[^>]+>")


def clean(text) -> str:
    if not text:
        return ""
    return " ".join(html.unescape(_TAG.sub(" ", str(text))).split())


class Adapter:
    """Subclasses implement fetch_jobs(slug, careers_url)."""

    name: str = ""

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        raise NotImplementedError

    def board_url(self, slug: str) -> str:
        """Human-facing careers page for this board."""
        return ""
