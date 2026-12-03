"""Find each candidate company's ATS board by trying slug guesses on every ATS.

    manage.py probe_companies                 # report only
    manage.py probe_companies --write         # also write jobs/fixtures/companies.json
    manage.py probe_companies --name Zalando  # probe a single candidate
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.core.management.base import BaseCommand

from jobs.ats import ADAPTERS
from jobs.scraper import classify
from jobs.seed_candidates import CANDIDATES

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "companies.json"
PROBE_ATS = ["greenhouse", "lever", "ashby", "personio", "smartrecruiters", "recruitee", "workable"]


def slug_guesses(name: str, extra: list[str]) -> list[str]:
    base = re.sub(r"\(.*?\)|/.*$", "", name).strip().lower()
    words = re.findall(r"[a-z0-9]+", base)
    guesses = [*extra, "".join(words), "-".join(words)]
    return list(dict.fromkeys(g for g in guesses if g))


def probe_tasks(name: str, extra: list[str]) -> list[tuple[str, str, str]]:
    pinned = [tuple(e.split(":", 1)) for e in extra if ":" in e]
    if pinned:
        return [(name, ats, slug) for ats, slug in pinned]
    return [(name, ats, slug) for slug in slug_guesses(name, extra) for ats in PROBE_ATS]


class Command(BaseCommand):
    help = "Probe candidate companies across all ATSs and optionally write the seed fixture."

    def add_arguments(self, parser):
        parser.add_argument("--write", action="store_true", help=f"Write {FIXTURE.name}")
        parser.add_argument("--name", action="append", default=[], help="Only probe these candidates.")
        parser.add_argument("--workers", type=int, default=16)

    def handle(self, *args, write, name, workers, **opts):
        candidates = [(n, e) for n, e in CANDIDATES if not name or n in name]
        tasks = [t for n, extra in candidates for t in probe_tasks(n, extra)]
        self.stdout.write(f"Probing {len(candidates)} companies with {len(tasks)} requests...")

        def probe(task):
            n, ats, slug = task
            try:
                jobs = ADAPTERS[ats].fetch_jobs(slug)
            except Exception:  # noqa: BLE001 - any failure just means "not this board"
                return None
            if not jobs:
                return None
            return n, ats, slug, len(jobs), sum(classify(j) is not None for j in jobs)

        hits: dict[str, list[tuple]] = {}
        with ThreadPoolExecutor(workers) as pool:
            for res in pool.map(probe, tasks):
                if res:
                    hits.setdefault(res[0], []).append(res)

        chosen = []
        for n, _ in candidates:
            options = sorted(hits.get(n, []), key=lambda r: (r[4], r[3]), reverse=True)
            if not options:
                self.stdout.write(self.style.WARNING(f"{n:<34} -- no board found"))
                continue
            best = options[0]
            others = ", ".join(f"{a}/{s}({t})" for _, a, s, t, _ in options[1:])
            self.stdout.write(f"{n:<34} {best[1]:<16} {best[2]:<26} {best[3]:>5} jobs {best[4]:>4} relevant"
                              + (f"   [also: {others}]" if others else ""))
            chosen.append(best)

        self.stdout.write(self.style.SUCCESS(f"\nFound boards for {len(chosen)}/{len(candidates)} companies."))
        if write:
            existing = json.loads(FIXTURE.read_text()) if FIXTURE.exists() and name else []
            by_key = {(e["fields"]["ats"], e["fields"]["ats_slug"]): e for e in existing}
            for n, ats, slug, *_ in chosen:
                by_key[(ats, slug)] = {"model": "jobs.company", "fields": {
                    "name": n, "ats": ats, "ats_slug": slug,
                    "careers_url": ADAPTERS[ats].board_url(slug), "active": True,
                    "last_error": "", "created_at": "2026-01-01T00:00:00Z"}}
            entries = sorted(by_key.values(), key=lambda e: e["fields"]["name"].lower())
            for pk, e in enumerate(entries, 1):
                e["pk"] = pk
            FIXTURE.parent.mkdir(exist_ok=True)
            FIXTURE.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
            self.stdout.write(f"Wrote {len(entries)} companies to {FIXTURE}")
