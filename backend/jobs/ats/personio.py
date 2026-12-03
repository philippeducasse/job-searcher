import xml.etree.ElementTree as ET

from .base import Adapter, BoardNotFound, NormalizedJob, clean, fetch, parse_dt


class PersonioAdapter(Adapter):
    name = "personio"
    TLDS = ("de", "com")

    def board_url(self, slug: str) -> str:
        return f"https://{slug}.jobs.personio.de"

    def fetch_jobs(self, slug: str, careers_url: str = "") -> list[NormalizedJob]:
        last: Exception | None = None
        for tld in self.TLDS:
            try:
                resp = fetch(f"https://{slug}.jobs.personio.{tld}/xml?language=en")
            except BoardNotFound as exc:
                last = exc
                continue
            # Unknown boards redirect to personio.com marketing pages (HTML).
            if b"<workzag-jobs" not in resp.content[:2000]:
                last = BoardNotFound(f"{slug}.jobs.personio.{tld}")
                continue
            return self.parse_xml(resp.content, slug, tld)
        raise last or BoardNotFound(slug)

    @staticmethod
    def parse_xml(content: bytes, slug: str, tld: str = "de") -> list[NormalizedJob]:
        root = ET.fromstring(content)
        jobs = []
        for pos in root.iter("position"):
            pid = (pos.findtext("id") or "").strip()
            if not pid:
                continue
            locations = [pos.findtext("office")]
            locations += [o.text for o in pos.findall("additionalOffices/office")]
            jobs.append(NormalizedJob(
                external_id=pid,
                title=clean(pos.findtext("name")),
                apply_url=(pos.findtext("applyUrl") or "").strip()
                or f"https://{slug}.jobs.personio.{tld}/job/{pid}",
                locations=[clean(l) for l in locations if l and l.strip()],
                department=clean(pos.findtext("department")),
                posted_at=parse_dt(pos.findtext("createdAt")),
            ))
        return jobs
