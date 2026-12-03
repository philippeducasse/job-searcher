from django.core.management.base import BaseCommand, CommandError

from jobs.models import Company
from jobs.scraper import run_scrape, running_run


class Command(BaseCommand):
    help = "Fetch all active company job boards and sync relevant jobs."

    def add_arguments(self, parser):
        parser.add_argument("--company", action="append", default=[],
                            help="Only scrape this company (name, case-insensitive). Repeatable.")
        parser.add_argument("--force", action="store_true", help="Run even if another scrape is in progress.")

    def handle(self, *args, company, force, verbosity, **opts):
        if not force and running_run():
            raise CommandError("A scrape is already running (use --force to override).")
        qs = Company.objects.filter(active=True)
        if company:
            qs = Company.objects.none()
            for name in company:
                match = Company.objects.filter(name__iexact=name)
                if not match.exists():
                    raise CommandError(f"Unknown company: {name}")
                qs = qs | match

        def progress(run, c):
            if verbosity >= 2:
                status = self.style.ERROR(c.name + " FAILED") if c.name in run.errors else c.name
                self.stdout.write(f"[{run.companies_done}/{run.companies_total}] {status}")

        run = run_scrape(qs, on_progress=progress)
        self.stdout.write(self.style.SUCCESS(
            f"Scraped {run.companies_done} companies: {run.jobs_found} relevant jobs, "
            f"{run.jobs_new} new, {run.jobs_closed} closed, {len(run.errors)} errors."))
        for name, err in sorted(run.errors.items()):
            self.stdout.write(self.style.WARNING(f"  {name}: {err}"))
