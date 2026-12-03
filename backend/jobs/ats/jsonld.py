"""Fallback adapter: read schema.org JobPosting JSON-LD from a careers page.

Works for career sites that embed structured data for Google for Jobs. Only the
given page is read; the "slug" is unused and the careers URL is the source.
"""
from __future__ import annotations

import hashlib
import json
import re

from .base import HTML_HEADERS, Adapter, NormalizedJob, clean, fetch, parse_dt

_LD_SCRIPT = re.compile(
    r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL
)


def _as_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _walk(node):
    """Yield every dict in a JSON-LD tree (handles @graph, lists, ItemList)."""
    if isinstance(node, list):
        for x in node:
            yield from _walk(x)
    elif isinstance(node, dict):
        yield node
        for key in ("@graph", "itemListElement", "item", "mainEntity"):
            if key in node:
                yield from _walk(node[key])


def _is_posting(d: dict) -> bool:
    return any(str(t).lower() == "jobposting" for t in _as_list(d.get("@type")))


def extract_postings(html: str) -> list[dict]:
    out = []
    for raw in _LD_SCRIPT.findall(html):
        try:
            data = json.loads(raw.strip())
        except ValueError:
            continue
        out += [d for d in _walk(data) if _is_posting(d)]
    return out


def _place(p) -> tuple[str, str]:
    """(display string, country) for a schema.org Place / PostalAddress / string."""
    if isinstance(p, str):
        return p, ""
    if not isinstance(p, dict):
        return "", ""
    addr = p.get("address", p)
    if isinstance(addr, str):
        return addr, ""
    country = addr.get("addressCountry") or ""
    if isinstance(country, dict):
        country = country.get("name") or country.get("identifier") or ""
    parts = [addr.get("addressLocality"), addr.get("addressRegion"), country]
    return ", ".join(str(x) for x in parts if x), str(country)


class JsonLdAdapter(Adapter):
    name = "jsonld"

    def board_url(self, slug: str) -> str:
        return ""

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        if not careers_url:
            raise ValueError("JSON-LD companies need a careers_url")
        html = fetch(careers_url, headers=HTML_HEADERS).text
        return self.parse_html(html, careers_url)

    @classmethod
    def parse_html(cls, html: str, page_url: str) -> list[NormalizedJob]:
        return [cls.parse(p, page_url) for p in extract_postings(html)]

    @staticmethod
    def parse(p: dict, page_url: str) -> NormalizedJob:
        title = clean(p.get("title") or p.get("name"))
        locations, countries = [], []
        for loc in _as_list(p.get("jobLocation")):
            text, country = _place(loc)
            locations.append(text)
            countries.append(country)
        remote = None
        if str(p.get("jobLocationType", "")).upper() == "TELECOMMUTE":
            remote = True
            locations.append("Remote")
            for req in _as_list(p.get("applicantLocationRequirements")):
                text = req.get("name") if isinstance(req, dict) else str(req)
                if text:
                    locations.append(f"Remote - {text}")
                    countries.append(text)
        url = p.get("url") or p.get("sameAs") or page_url
        ident = p.get("identifier")
        if isinstance(ident, dict):
            ident = ident.get("value") or ident.get("@id")
        ext_id = str(ident or "") or (url if url != page_url else "")
        if not ext_id:
            ext_id = hashlib.sha1(f"{title}|{'|'.join(locations)}".encode()).hexdigest()[:16]
        org = p.get("hiringOrganization") or {}
        dept = p.get("occupationalCategory") or (org.get("department") if isinstance(org, dict) else "")
        return NormalizedJob(
            external_id=ext_id[:300],
            title=title,
            apply_url=url,
            locations=[clean(l) for l in locations if l],
            countries=[c for c in countries if c],
            remote=remote,
            department=clean(dept if isinstance(dept, str) else ""),
            posted_at=parse_dt(p.get("datePosted")),
        )
