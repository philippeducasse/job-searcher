from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.core.management.base import BaseCommand

from jobs.ats import BoardNotFound
from jobs.models import Company
from jobs.scraper import classify, fetch_company


class Command(BaseCommand):
    help = "Hit every company board and report job counts and errors (no DB writes unless --deactivate)."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="Include inactive companies.")
        parser.add_argument("--deactivate", action="store_true",
                            help="Deactivate companies whose board is not found or has no postings.")

    def handle(self, *args, all, deactivate, **opts):
        companies = list(Company.objects.all() if all else Company.objects.filter(active=True))

        def check(c):
            try:
                jobs = fetch_company(c)
                return c, len(jobs), sum(classify(j) is not None for j in jobs), None
            except Exception as exc:  # noqa: BLE001
                return c, 0, 0, exc

        dead = []
        with ThreadPoolExecutor(settings.SCRAPER["MAX_WORKERS"]) as pool:
            for c, total, relevant, exc in pool.map(check, companies):
                label = f"{c.name:<32} {c.ats:<16} {c.ats_slug:<28}"
                if isinstance(exc, BoardNotFound):
                    dead.append(c)
                    self.stdout.write(self.style.ERROR(f"{label} NOT FOUND"))
                elif exc:
                    self.stdout.write(self.style.WARNING(f"{label} ERROR {type(exc).__name__}: {exc}"[:200]))
                elif total == 0:
                    dead.append(c)
                    self.stdout.write(self.style.WARNING(f"{label} 0 postings"))
                else:
                    self.stdout.write(f"{label} {total:>5} postings, {relevant:>4} relevant")

        self.stdout.write(f"\n{len(companies) - len(dead)}/{len(companies)} boards OK.")
        if deactivate and dead:
            Company.objects.filter(pk__in=[c.pk for c in dead]).update(active=False)
            self.stdout.write(self.style.WARNING(f"Deactivated {len(dead)} companies."))
