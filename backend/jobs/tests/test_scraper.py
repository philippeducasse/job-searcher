from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from jobs.ats.base import BoardNotFound, NormalizedJob
from jobs.models import Company, Job, ScrapeRun
from jobs.scraper import classify, run_scrape, running_run, sync_company_jobs


def nj(ext_id, title="Backend Engineer", locations=("Berlin, Germany",), **kw):
    return NormalizedJob(external_id=ext_id, title=title, apply_url=f"https://x.test/{ext_id}",
                         locations=list(locations), **kw)


class ClassifyTests(TestCase):
    def test_relevant(self):
        f = classify(nj("1", "Senior Backend Engineer"))
        self.assertEqual((f["role_category"], f["seniority"], f["is_berlin"]), ("backend", "senior", True))

    def test_irrelevant_role_or_location(self):
        self.assertIsNone(classify(nj("1", "Account Executive")))
        self.assertIsNone(classify(nj("1", locations=["Munich"])))

    def test_title_remote_hint(self):
        job = nj("1", "Software Engineer - EMEA Remote", locations=["France"], countries=["FR"], remote=True)
        self.assertTrue(classify(job)["is_remote_de"])
        job = nj("1", "Software Engineer - US Remote", locations=["New York"], countries=["US"], remote=True)
        self.assertIsNone(classify(job))


class SyncTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Acme", ats="greenhouse", ats_slug="acme")

    def test_insert_update_and_close(self):
        t0 = timezone.now() - timedelta(days=2)
        r = sync_company_jobs(self.company, [nj("1"), nj("2"), nj("3", "Sales Manager")], now=t0)
        self.assertEqual((r.found, r.new, r.closed), (2, 2, 0))
        first_seen = Job.objects.get(external_id="1").first_seen_at

        t1 = timezone.now()
        r = sync_company_jobs(self.company, [nj("1", "Senior Backend Engineer"), nj("4", "iOS Engineer")], now=t1)
        self.assertEqual((r.found, r.new, r.closed), (2, 1, 1))
        j1 = Job.objects.get(external_id="1")
        self.assertEqual(j1.title, "Senior Backend Engineer")
        self.assertEqual(j1.seniority, "senior")
        self.assertEqual(j1.first_seen_at, first_seen)
        self.assertEqual(j1.last_seen_at, t1)
        self.assertFalse(Job.objects.get(external_id="2").is_active)
        self.assertEqual(Job.objects.get(external_id="2").last_seen_at, t0)

        r = sync_company_jobs(self.company, [nj("2")])  # reappears
        self.assertEqual((r.new, r.closed), (0, 2))
        self.assertTrue(Job.objects.get(external_id="2").is_active)
        self.assertEqual(Job.objects.filter(is_active=True).count(), 1)

        self.company.refresh_from_db()
        self.assertIsNotNone(self.company.last_scraped_at)

    def test_rescrape_keeps_applied_at(self):
        sync_company_jobs(self.company, [nj("1")])
        applied = timezone.now() - timedelta(days=1)
        Job.objects.filter(external_id="1").update(applied_at=applied)
        sync_company_jobs(self.company, [nj("1", "Senior Backend Engineer")])
        sync_company_jobs(self.company, [])  # closed
        sync_company_jobs(self.company, [nj("1")])  # reopened
        self.assertEqual(Job.objects.get(external_id="1").applied_at, applied)

    def test_rescrape_keeps_archived_at(self):
        sync_company_jobs(self.company, [nj("1")])
        archived = timezone.now() - timedelta(days=1)
        Job.objects.filter(external_id="1").update(archived_at=archived)
        sync_company_jobs(self.company, [])  # closed
        sync_company_jobs(self.company, [nj("1", "Senior Backend Engineer")])  # reopened
        self.assertEqual(Job.objects.get(external_id="1").archived_at, archived)

    def test_job_that_becomes_irrelevant_is_closed(self):
        sync_company_jobs(self.company, [nj("1")])
        sync_company_jobs(self.company, [nj("1", locations=["Remote - US"])])
        self.assertFalse(Job.objects.get(external_id="1").is_active)


class RunScrapeTests(TestCase):
    def setUp(self):
        self.ok = Company.objects.create(name="Ok", ats="lever", ats_slug="ok")
        self.bad = Company.objects.create(name="Bad", ats="lever", ats_slug="bad", last_error="")
        Company.objects.create(name="Off", ats="lever", ats_slug="off", active=False)

    def fake_fetcher(self, company):
        if company.name == "Bad":
            raise BoardNotFound("bad")
        if company.name == "Off":
            raise AssertionError("inactive company scraped")
        return [nj("a"), nj("b", "Frontend Developer", ["Remote - Germany"])]

    def test_failure_is_isolated(self):
        Job.objects.create(company=self.bad, external_id="old", title="Backend Engineer",
                           role_category="backend", apply_url="https://x.test", last_seen_at=timezone.now())
        run = run_scrape(fetcher=self.fake_fetcher)
        self.assertEqual(run.status, ScrapeRun.Status.DONE)
        self.assertEqual((run.companies_total, run.companies_done), (2, 2))
        self.assertEqual((run.jobs_found, run.jobs_new, run.jobs_closed), (2, 2, 0))
        self.assertIn("Bad", run.errors)
        self.bad.refresh_from_db()
        self.assertIn("BoardNotFound", self.bad.last_error)
        # Jobs of a failing board are left alone.
        self.assertTrue(Job.objects.get(external_id="old").is_active)
        self.assertIsNotNone(run.finished_at)

    def test_running_run_detection(self):
        self.assertIsNone(running_run())
        run = ScrapeRun.objects.create()
        self.assertEqual(running_run(), run)
        ScrapeRun.objects.filter(pk=run.pk).update(started_at=timezone.now() - timedelta(hours=2))
        self.assertIsNone(running_run())
        run.refresh_from_db()
        self.assertEqual(run.status, ScrapeRun.Status.FAILED)
