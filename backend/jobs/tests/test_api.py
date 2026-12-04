from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from jobs.ats.base import NormalizedJob
from jobs.ats.detect import Detected, DetectionError
from jobs.models import Company, Job, ScrapeRun


def make_job(company, ext, title="Backend Engineer", cat="backend", seniority="", berlin=True, remote=False,
             active=True, age_days=0):
    j = Job.objects.create(company=company, external_id=ext, title=title, role_category=cat, seniority=seniority,
                           is_berlin=berlin, is_remote_de=remote, is_active=active,
                           apply_url=f"https://x.test/{ext}", last_seen_at=timezone.now())
    if age_days:
        Job.objects.filter(pk=j.pk).update(first_seen_at=timezone.now() - timedelta(days=age_days))
    return j


class JobApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.acme = Company.objects.create(name="Acme", ats="greenhouse", ats_slug="acme")
        self.beta = Company.objects.create(name="Beta", ats="lever", ats_slug="beta")
        self.off = Company.objects.create(name="Off", ats="lever", ats_slug="off", active=False)
        make_job(self.acme, "1", "Senior Backend Engineer", "backend", "senior")
        make_job(self.acme, "2", "Frontend Developer", "frontend", berlin=False, remote=True, age_days=10)
        make_job(self.beta, "3", "Data Engineer", "data", "junior", berlin=True, remote=True)
        make_job(self.beta, "4", "Old Backend Engineer", "backend", active=False)
        make_job(self.off, "5", "Hidden Engineer", "software")

    def ids(self, **params):
        r = self.api.get("/api/jobs/", params)
        self.assertEqual(r.status_code, 200, r.content)
        return sorted(int(j["apply_url"].rsplit("/", 1)[1]) for j in r.json()["results"])

    def test_default_lists_active_jobs_of_active_companies(self):
        self.assertEqual(self.ids(), [1, 2, 3])
        self.assertEqual(self.ids(active="false"), [4])
        self.assertEqual(self.ids(active="all"), [1, 2, 3, 4])

    def test_filters(self):
        self.assertEqual(self.ids(q="backend"), [1])
        self.assertEqual(self.ids(q="beta"), [3])
        self.assertEqual(self.ids(role_category="backend,frontend"), [1, 2])
        self.assertEqual(self.api.get("/api/jobs/?role_category=data&role_category=frontend").json()["count"], 2)
        self.assertEqual(self.ids(location="berlin"), [1, 3])
        self.assertEqual(self.ids(location="remote"), [2, 3])
        self.assertEqual(self.ids(company=self.beta.pk), [3])
        self.assertEqual(self.ids(seniority="senior"), [1])
        self.assertEqual(self.ids(seniority="none"), [2])
        self.assertEqual(self.ids(since_days=3), [1, 3])

    def test_bad_params(self):
        self.assertEqual(self.api.get("/api/jobs/", {"since_days": "x"}).status_code, 400)
        self.assertEqual(self.api.get("/api/jobs/", {"company": "x"}).status_code, 400)

    def test_ordering_and_shape(self):
        r = self.api.get("/api/jobs/", {"ordering": "title"}).json()
        self.assertEqual([j["title"] for j in r["results"]],
                         ["Data Engineer", "Frontend Developer", "Senior Backend Engineer"])
        j = r["results"][0]
        self.assertEqual(j["company"]["name"], "Beta")
        self.assertEqual(j["role_category_label"], "Data / ML engineering")

    def test_facets_exclude_own_dimension(self):
        f = self.api.get("/api/facets/", {"role_category": "backend"}).json()
        self.assertEqual(f["total"], 1)
        cats = {c["value"]: c["count"] for c in f["role_category"]}
        self.assertEqual((cats["backend"], cats["frontend"], cats["data"]), (1, 1, 1))
        companies = {c["label"]: c["count"] for c in f["company"]}
        self.assertEqual(companies, {"Acme": 1})
        loc = {l["value"]: l["count"] for l in f["location"]}
        self.assertEqual(loc, {"": 1, "berlin": 1, "remote": 0})


class AppliedApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.c = Company.objects.create(name="Acme", ats="greenhouse", ats_slug="acme")
        self.j1 = make_job(self.c, "1")
        self.j2 = make_job(self.c, "2")

    def test_mark_and_unmark(self):
        r = self.api.post(f"/api/jobs/{self.j1.pk}/applied/")
        self.assertEqual(r.status_code, 200)
        first = r.json()["applied_at"]
        self.assertIsNotNone(first)
        # Clicking Apply again keeps the original date.
        self.assertEqual(self.api.post(f"/api/jobs/{self.j1.pk}/applied/").json()["applied_at"], first)
        r = self.api.delete(f"/api/jobs/{self.j1.pk}/applied/")
        self.assertIsNone(r.json()["applied_at"])
        self.assertEqual(self.api.post("/api/jobs/9999/applied/").status_code, 404)

    def test_filter_and_facet(self):
        self.api.post(f"/api/jobs/{self.j1.pk}/applied/")
        ids = lambda **p: [j["id"] for j in self.api.get("/api/jobs/", p).json()["results"]]
        self.assertEqual(ids(applied="yes"), [self.j1.pk])
        self.assertEqual(ids(applied="no"), [self.j2.pk])
        f = {x["value"]: x["count"] for x in self.api.get("/api/facets/", {"applied": "yes"}).json()["applied"]}
        self.assertEqual(f, {"": 2, "no": 1, "yes": 1})

    def test_applied_view_includes_closed_postings(self):
        self.api.post(f"/api/jobs/{self.j1.pk}/applied/")
        Job.objects.filter(pk=self.j1.pk).update(is_active=False)
        self.assertEqual(self.api.get("/api/jobs/", {"applied": "yes"}).json()["count"], 1)
        self.assertEqual(self.api.get("/api/jobs/", {"applied": "yes", "active": "true"}).json()["count"], 0)
        self.assertEqual(self.api.get("/api/jobs/").json()["count"], 1)  # only j2
        for params in ({}, {"applied": "yes"}):
            f = {x["value"]: x["count"] for x in self.api.get("/api/facets/", params).json()["applied"]}
            self.assertEqual(f, {"": 1, "no": 1, "yes": 1}, params)


class ArchivedApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.c = Company.objects.create(name="Acme", ats="greenhouse", ats_slug="acme")
        self.j1 = make_job(self.c, "1")
        self.j2 = make_job(self.c, "2")

    def ids(self, **params):
        return [j["id"] for j in self.api.get("/api/jobs/", params).json()["results"]]

    def facet(self, **params):
        return {x["value"]: x["count"] for x in self.api.get("/api/facets/", params).json()["archived"]}

    def test_archive_and_unarchive(self):
        r = self.api.post(f"/api/jobs/{self.j1.pk}/archived/")
        self.assertEqual(r.status_code, 200)
        first = r.json()["archived_at"]
        self.assertIsNotNone(first)
        self.assertEqual(self.api.post(f"/api/jobs/{self.j1.pk}/archived/").json()["archived_at"], first)
        self.assertIsNone(self.api.delete(f"/api/jobs/{self.j1.pk}/archived/").json()["archived_at"])
        self.assertEqual(self.api.post("/api/jobs/9999/archived/").status_code, 404)

    def test_archived_jobs_hidden_by_default(self):
        self.api.post(f"/api/jobs/{self.j1.pk}/archived/")
        self.assertEqual(self.ids(), [self.j2.pk])
        self.assertEqual(self.ids(archived="yes"), [self.j1.pk])
        self.assertEqual(sorted(self.ids(archived="all")), sorted([self.j1.pk, self.j2.pk]))
        self.assertEqual(self.facet(), {"no": 1, "all": 2, "yes": 1})
        self.assertEqual(self.api.get("/api/facets/").json()["total"], 1)

    def test_archived_view_includes_closed_postings(self):
        self.api.post(f"/api/jobs/{self.j1.pk}/archived/")
        Job.objects.filter(pk=self.j1.pk).update(is_active=False)
        self.assertEqual(self.ids(archived="yes"), [self.j1.pk])
        self.assertEqual(self.ids(archived="yes", active="true"), [])

    def test_applied_view_includes_archived_applications(self):
        self.api.post(f"/api/jobs/{self.j1.pk}/applied/")
        self.api.post(f"/api/jobs/{self.j1.pk}/archived/")
        self.assertEqual(self.ids(applied="yes"), [self.j1.pk])
        self.assertEqual(self.ids(applied="yes", archived="no"), [])
        self.assertEqual(self.ids(), [self.j2.pk])


class CompanyApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def test_list_and_toggle(self):
        c = Company.objects.create(name="Acme", ats="greenhouse", ats_slug="acme")
        make_job(c, "1")
        make_job(c, "2", active=False)
        r = self.api.get("/api/companies/").json()
        self.assertEqual(r[0]["active_jobs"], 1)
        r = self.api.patch(f"/api/companies/{c.pk}/", {"active": False}, format="json")
        self.assertEqual(r.status_code, 200)
        c.refresh_from_db()
        self.assertFalse(c.active)
        # ATS fields are read-only.
        self.api.patch(f"/api/companies/{c.pk}/", {"ats_slug": "evil"}, format="json")
        c.refresh_from_db()
        self.assertEqual(c.ats_slug, "acme")

    @mock.patch("jobs.api.fetch_company")
    @mock.patch("jobs.api.detect")
    def test_create_detects_and_scrapes(self, detect, fetch):
        detect.return_value = Detected("ashby", "linear")
        fetch.return_value = [NormalizedJob("x1", "Backend Engineer", "https://x.test/1", ["Berlin"])]
        r = self.api.post("/api/companies/", {"careers_url": "https://linear.app/careers"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual((body["name"], body["ats"], body["ats_slug"]), ("Linear", "ashby", "linear"))
        self.assertEqual(body["careers_url"], "https://jobs.ashbyhq.com/linear")
        self.assertEqual(body["active_jobs"], 1)

        r = self.api.post("/api/companies/", {"careers_url": "https://jobs.ashbyhq.com/linear"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Already tracked", r.json()["careers_url"])

    @mock.patch("jobs.api.detect", side_effect=DetectionError("nothing here"))
    def test_create_detection_failure(self, _):
        r = self.api.post("/api/companies/", {"careers_url": "https://example.com"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["careers_url"], "nothing here")
        self.assertFalse(Company.objects.exists())

    @mock.patch("jobs.api.fetch_company", side_effect=RuntimeError("boom"))
    @mock.patch("jobs.api.detect", return_value=Detected("lever", "acme"))
    def test_create_keeps_company_when_first_scrape_fails(self, *_):
        r = self.api.post("/api/companies/", {"careers_url": "https://jobs.lever.co/acme", "name": "ACME"},
                          format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["name"], "ACME")
        self.assertIn("boom", r.json()["last_error"])


class ScrapeApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def test_latest_empty(self):
        self.assertEqual(self.api.get("/api/scrape/latest/").status_code, 204)

    @mock.patch("jobs.scraper.threading.Thread")
    def test_start_and_refuse_concurrent(self, thread):
        r = self.api.post("/api/scrape/")
        self.assertEqual(r.status_code, 202)
        thread.return_value.start.assert_called_once()
        r2 = self.api.post("/api/scrape/")
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.json()["id"], r.json()["id"])
        latest = self.api.get("/api/scrape/latest/").json()
        self.assertEqual((latest["id"], latest["status"]), (r.json()["id"], ScrapeRun.Status.RUNNING))
