"""Scrape all active companies and sync their relevant jobs into the database.

Network fetches run in a thread pool; all database writes happen on the calling
thread as results arrive, which keeps SQLite free of write contention.
"""
from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections, transaction
from django.utils import timezone

from .ats import get_adapter
from .ats.base import NormalizedJob
from .filters import classify_location, classify_role, title_location_hints
from .models import Company, Job, ScrapeRun

log = logging.getLogger(__name__)

# A run still "running" after this long is assumed dead (e.g. the process was killed).
STALE_RUN_AFTER = timedelta(hours=1)


UPDATE_FIELDS = ["title", "location_raw", "department", "is_berlin", "is_remote_de", "role_category",
                 "seniority", "apply_url", "posted_at", "last_seen_at", "is_active"]


@dataclass
class SyncResult:
    found: int = 0
    new: int = 0
    closed: int = 0


def classify(nj: NormalizedJob) -> dict | None:
    """Model field values for a relevant posting, or None if it is not relevant."""
    role = classify_role(nj.title, nj.department)
    if role is None:
        return None
    loc = classify_location(nj.locations + title_location_hints(nj.title), nj.countries, nj.remote)
    if not loc.relevant:
        return None
    return {
        "title": nj.title[:500],
        "location_raw": nj.location_display or ("Remote" if loc.is_remote_de else ""),
        "department": nj.department[:300],
        "is_berlin": loc.is_berlin,
        "is_remote_de": loc.is_remote_de,
        "role_category": role.category,
        "seniority": role.seniority,
        "apply_url": nj.apply_url[:1000],
        "posted_at": nj.posted_at,
    }


def sync_company_jobs(company: Company, postings: list[NormalizedJob], now=None) -> SyncResult:
    """Upsert relevant postings for one company and close the ones that vanished."""
    now = now or timezone.now()
    wanted: dict[str, dict] = {}
    for nj in postings:
        if not nj.external_id or not nj.apply_url:
            continue
        fields = classify(nj)
        if fields is not None:
            wanted[nj.external_id[:300]] = fields

    result = SyncResult(found=len(wanted))
    with transaction.atomic():
        existing = {j.external_id: j for j in company.jobs.all()}
        to_create, to_update = [], []
        for ext_id, fields in wanted.items():
            job = existing.get(ext_id)
            if job is None:
                to_create.append(Job(company=company, external_id=ext_id, last_seen_at=now,
                                     is_active=True, **fields))
            else:
                for k, v in fields.items():
                    setattr(job, k, v)
                job.last_seen_at = now
                job.is_active = True
                to_update.append(job)
        stale = [j for ext_id, j in existing.items() if j.is_active and ext_id not in wanted]
        for j in stale:
            j.is_active = False
        Job.objects.bulk_create(to_create, batch_size=500)
        if to_update or stale:
            Job.objects.bulk_update(to_update + stale, UPDATE_FIELDS, batch_size=500)
        company.last_scraped_at = now
        company.last_error = ""
        company.save(update_fields=["last_scraped_at", "last_error"])
    result.new = len(to_create)
    result.closed = len(stale)
    return result


def fetch_company(company: Company) -> list[NormalizedJob]:
    return get_adapter(company.ats).fetch_jobs(company.ats_slug, company.careers_url)


def running_run() -> ScrapeRun | None:
    run = ScrapeRun.objects.filter(status=ScrapeRun.Status.RUNNING).first()
    if run and timezone.now() - run.started_at > STALE_RUN_AFTER:
        run.status = ScrapeRun.Status.FAILED
        run.finished_at = timezone.now()
        run.errors = {**run.errors, "_run": "abandoned (timed out)"}
        run.save(update_fields=["status", "finished_at", "errors"])
        return None
    return run


def run_scrape(companies=None, run: ScrapeRun | None = None, fetcher=fetch_company,
               on_progress=None) -> ScrapeRun:
    """Scrape the given companies (default: all active ones) and record a ScrapeRun."""
    companies = list(companies if companies is not None else Company.objects.filter(active=True))
    run = run or ScrapeRun.objects.create()
    run.companies_total = len(companies)
    run.save(update_fields=["companies_total"])
    errors: dict[str, str] = {}

    try:
        workers = max(1, min(settings.SCRAPER["MAX_WORKERS"], len(companies) or 1))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(fetcher, c): c for c in companies}
            for fut in as_completed(futures):
                company = futures[fut]
                try:
                    result = sync_company_jobs(company, fut.result())
                    run.jobs_found += result.found
                    run.jobs_new += result.new
                    run.jobs_closed += result.closed
                except Exception as exc:  # noqa: BLE001 - one bad board must not abort the run
                    msg = f"{type(exc).__name__}: {exc}"[:1000]
                    log.warning("scrape failed for %s: %s", company, msg)
                    errors[company.name] = msg
                    Company.objects.filter(pk=company.pk).update(last_error=msg,
                                                                 last_scraped_at=timezone.now())
                run.companies_done += 1
                run.errors = errors
                run.save(update_fields=["companies_done", "jobs_found", "jobs_new", "jobs_closed", "errors"])
                if on_progress:
                    on_progress(run, company)
        run.status = ScrapeRun.Status.DONE
    except Exception as exc:  # noqa: BLE001
        run.status = ScrapeRun.Status.FAILED
        errors["_run"] = f"{type(exc).__name__}: {exc}"
        run.errors = errors
        raise
    finally:
        run.finished_at = timezone.now()
        run.save()
    return run


_lock = threading.Lock()


def start_background_scrape() -> tuple[ScrapeRun, bool]:
    """Start a scrape in a daemon thread. Returns (run, started); started is False
    when a run was already in progress (that run is returned instead)."""
    with _lock:
        current = running_run()
        if current:
            return current, False
        run = ScrapeRun.objects.create(companies_total=Company.objects.filter(active=True).count())

    def target():
        try:
            run_scrape(run=run)
        except Exception:  # noqa: BLE001
            log.exception("background scrape failed")
        finally:
            close_old_connections()

    threading.Thread(target=target, name=f"scrape-{run.pk}", daemon=True).start()
    return run, True
